import os
import uuid
import shutil
from pathlib import Path
from typing import Optional, BinaryIO
from datetime import datetime
from loguru import logger
from fastapi import UploadFile, HTTPException
from config import Config


class FileUtils:
    """
    Utilities for file handling, validation, and cleanup.
    Ensures privacy-compliant temporary file management.
    """
    
    @staticmethod
    def generate_unique_filename(extension: str = "mp4") -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        return f"{timestamp}_{unique_id}.{extension}"
    
    @staticmethod
    def validate_video_file(file: UploadFile) -> None:
        if not file:
            raise HTTPException(status_code=400, detail="No file uploaded")
        
        allowed_extensions = [".mp4", ".avi", ".mov", ".mkv", ".webm"]
        file_ext = Path(file.filename).suffix.lower()
        
        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed: {', '.join(allowed_extensions)}"
            )
        
        allowed_content_types = [
            "video/mp4",
            "video/avi",
            "video/x-msvideo",
            "video/quicktime",
            "video/x-matroska",
            "video/webm",
        ]

        raw_content_type = (file.content_type or "").strip().lower()
        base_content_type = raw_content_type.split(";")[0].strip()

        if base_content_type and (
            base_content_type not in allowed_content_types
            and not base_content_type.startswith("video/")
        ):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid content type: {file.content_type}"
            )
        
        logger.info(f"Video file validated: {file.filename} ({file.content_type})")
    
    @staticmethod
    async def save_upload_file(
        upload_file: UploadFile,
        destination_dir: Path = Config.TEMP_DIR
    ) -> Path:
        try:
            FileUtils.validate_video_file(upload_file)
            FileUtils.ensure_directory(destination_dir)
            
            original_ext = Path(upload_file.filename).suffix
            unique_filename = FileUtils.generate_unique_filename(
                extension=original_ext.lstrip(".")
            )
            file_path = destination_dir / unique_filename

            # ── Stream file in 1 MB chunks ── no full-file RAM load ──────────
            chunk_size  = 1024 * 1024                                   # 1 MB
            max_bytes   = Config.MAX_VIDEO_SIZE_MB * 1024 * 1024
            total_bytes = 0

            with open(file_path, "wb") as buffer:
                while True:
                    chunk = await upload_file.read(chunk_size)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        buffer.close()
                        file_path.unlink(missing_ok=True)
                        raise HTTPException(
                            status_code=400,
                            detail=(
                                f"File too large: >{Config.MAX_VIDEO_SIZE_MB}MB. "
                                f"Please trim the video to under {Config.MAX_VIDEO_SIZE_MB}MB."
                            )
                        )
                    buffer.write(chunk)

            file_size_mb = total_bytes / (1024 * 1024)
            logger.info(f"File saved: {file_path} ({file_size_mb:.2f}MB)")
            return file_path
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to save upload file: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    @staticmethod
    def cleanup_file(file_path: Path) -> None:
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info(f"File deleted: {file_path}")
            else:
                logger.warning(f"File not found for deletion: {file_path}")
        except Exception as e:
            logger.error(f"Failed to delete file {file_path}: {str(e)}")
    
    @staticmethod
    def cleanup_files(*file_paths: Path) -> None:
        for file_path in file_paths:
            FileUtils.cleanup_file(file_path)
    
    @staticmethod
    def cleanup_directory(directory: Path, max_age_hours: int = 24) -> int:
        if not directory.exists():
            return 0
        
        deleted_count = 0
        current_time = datetime.now().timestamp()
        max_age_seconds = max_age_hours * 3600
        
        try:
            for file_path in directory.iterdir():
                if file_path.is_file():
                    file_age = current_time - file_path.stat().st_mtime
                    if file_age > max_age_seconds:
                        file_path.unlink()
                        deleted_count += 1
                        logger.info(f"Cleaned up old file: {file_path}")
        except Exception as e:
            logger.error(f"Error during directory cleanup: {str(e)}")
        
        logger.info(f"Cleanup complete: {deleted_count} files deleted from {directory}")
        return deleted_count
    
    @staticmethod
    def get_file_size_mb(file_path: Path) -> float:
        if not file_path.exists():
            return 0.0
        size_bytes = file_path.stat().st_size
        return size_bytes / (1024 * 1024)
    
    @staticmethod
    def ensure_directory(directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Directory ensured: {directory}")


class VideoFileContext:
    """
    Context manager for automatic video file cleanup.
    Ensures files are deleted even if processing fails.
    """
    
    def __init__(self, upload_file: UploadFile):
        self.upload_file = upload_file
        self.video_path: Optional[Path] = None
        self.related_files: list[Path] = []
    
    async def __aenter__(self) -> Path:
        self.video_path = await FileUtils.save_upload_file(self.upload_file)
        return self.video_path
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        files_to_delete = [self.video_path] + self.related_files
        FileUtils.cleanup_files(*files_to_delete)
        if exc_type:
            logger.error(f"Error during video processing: {exc_val}")
        return False
    
    def add_related_file(self, file_path: Path) -> None:
        self.related_files.append(file_path)


def schedule_cleanup_task():
    import asyncio
    
    async def cleanup_loop():
        while True:
            try:
                FileUtils.cleanup_directory(Config.TEMP_DIR, max_age_hours=24)
                FileUtils.cleanup_directory(Config.UPLOAD_DIR, max_age_hours=24)
                await asyncio.sleep(3600)
            except Exception as e:
                logger.error(f"Error in cleanup task: {str(e)}")
                await asyncio.sleep(3600)
    
    asyncio.create_task(cleanup_loop())
    logger.info("Scheduled cleanup task started")