import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Loader } from "@/components/ui/loader";
import {
  Video,
  Upload,
  Camera,
  Square,
  RotateCcw,
  Check,
  ArrowLeft,
  ArrowRight,
  AlertCircle,
  FileVideo,
} from "lucide-react";
import { ScreeningService } from "@/services";
import { toast } from "sonner";

type VideoStep = "options" | "camera" | "recording" | "preview" | "uploading" | "analyzing" | "complete";
type CaptureMode = "upload" | "live" | null;

export default function VideoOptions() {
  const navigate = useNavigate();
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const [recordedVideoBlob, setRecordedVideoBlob] = useState<Blob | null>(null);

  const [step, setStep] = useState<VideoStep>("options");
  const [isRecording, setIsRecording] = useState(false);
  const [recordingTime, setRecordingTime] = useState(0);
  const [currentCue, setCurrentCue] = useState<"left" | "right" | null>(null);
  const [recordedVideoUrl, setRecordedVideoUrl] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [captureMode, setCaptureMode] = useState<CaptureMode>(null);

  // Get child data from session storage
  const childId = sessionStorage.getItem("screeningChildId") || "";
  const childName = sessionStorage.getItem("screeningChildName") || "";
  const childAge = parseInt(sessionStorage.getItem("screeningChildAge") || "0");

  // Timer effect for recording
  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (isRecording) {
      interval = setInterval(() => {
        setRecordingTime((prev) => {
          const next = prev + 1;

          // Show audio cues at specific times
          if (next === 5) {
            setCurrentCue("left");
            setTimeout(() => setCurrentCue(null), 2000);
          } else if (next === 15) {
            setCurrentCue("right");
            setTimeout(() => setCurrentCue(null), 2000);
          }

          return next;
        });
      }, 1000);
    }
    return () => clearInterval(interval);
  }, [isRecording, recordingTime]);

  // Cleanup video URL on unmount
  useEffect(() => {
    return () => {
      if (recordedVideoUrl) {
        URL.revokeObjectURL(recordedVideoUrl);
      }
    };
  }, [recordedVideoUrl]);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if ((step === "camera" || step === "recording") && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
    }
  }, [step]);

  const stopCaptureStream = () => {
    const stream = streamRef.current || (videoRef.current?.srcObject as MediaStream | null);
    if (!stream) {
      return;
    }

    stream.getTracks().forEach((track) => track.stop());
    streamRef.current = null;

    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  };

  const getSupportedRecordingMimeType = (): string | undefined => {
    const candidates = [
      "video/webm;codecs=vp9,opus",
      "video/webm;codecs=vp8,opus",
      "video/webm",
      "video/mp4",
    ];

    return candidates.find((mimeType) => MediaRecorder.isTypeSupported(mimeType));
  };

  const startCamera = async () => {
    try {
      setCameraError(null);
      setCaptureMode("live");
      stopCaptureStream();

      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user" },
        audio: true,
      });

      streamRef.current = stream;
      setStep("camera");
    } catch (err: any) {
      console.error("Camera error:", err);
      setCameraError("Unable to access camera. Please check permissions.");
    }
  };

  const startRecording = () => {
    const stream = streamRef.current || (videoRef.current?.srcObject as MediaStream | null);
    if (!stream) return;
    if (typeof MediaRecorder === "undefined") {
      toast.error("Live recording is not supported on this device/browser.");
      return;
    }
    
    setStep("recording");
    chunksRef.current = [];
    const recordingMimeType = getSupportedRecordingMimeType();
    const mediaRecorder = recordingMimeType
      ? new MediaRecorder(stream, { mimeType: recordingMimeType })
      : new MediaRecorder(stream);

    mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) {
        chunksRef.current.push(e.data);
      }
    };

    mediaRecorder.onstop = () => {
      const blobType =
        chunksRef.current[0]?.type || recordingMimeType || "video/webm";
      const blob = new Blob(chunksRef.current, { type: blobType });
      const url = URL.createObjectURL(blob);
      setRecordedVideoUrl(url);
      setRecordedVideoBlob(blob);

      if (captureMode === "live") {
        void submitScreening(blob);
        return;
      }

      setStep("preview");
    };

    mediaRecorderRef.current = mediaRecorder;
    mediaRecorder.start();
    setIsRecording(true);
    setRecordingTime(0);
    setCurrentCue(null);
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
      stopCaptureStream();
    }
  };

  const retake = () => {
    setRecordedVideoUrl(null);
    setRecordedVideoBlob(null);
    setRecordingTime(0);
    setCurrentCue(null);
    setSelectedFile(null);
    setCaptureMode(null);
    setStep("options");
  };

  const submitScreening = async (videoBlob: Blob) => {
    try {
      if (!childId || !childAge) {
        toast.error("Missing child information. Please try again.");
        navigate("/screening/new");
        return;
      }

      setStep("uploading");
      
      // Generate standard cue timings
      const cues = ScreeningService.generateStandardCues();

      console.log('[VideoOptions] Starting analysis...', {
        childId,
        childAge,
        videoBlobSize: videoBlob.size,
        videoBlobType: videoBlob.type,
      });

      // Call real API
      const result = await ScreeningService.analyzeScreening({
        videoBlob: videoBlob,
        childId: childId,
        ageMonths: childAge,
        cues: cues,
        onProgress: (progress) => {
          setUploadProgress(progress);
          if (progress >= 100) {
            setStep("analyzing");
          }
        },
      });

      console.log('[VideoOptions] Analysis complete:', result);
      
      // Store session_id for results page
      sessionStorage.setItem("lastScreeningSessionId", result.sessionId);
      
      setStep("complete");
    } catch (error: any) {
      console.error('[VideoOptions] Upload failed:', error);
      toast.error(error.message || "Failed to analyze video. Please try again.");
      setStep("preview");
    }
  };

  const uploadVideo = async () => {
    const videoBlob = recordedVideoBlob || selectedFile;
    if (!videoBlob) {
      toast.error("No video available to upload");
      return;
    }

    await submitScreening(videoBlob);
  };

  const handleComplete = () => {
    // Navigate to child detail page to see results
    navigate(`/children/${childId}`);
    
    // Clear child data after a small delay (so navigation works first)
    setTimeout(() => {
      sessionStorage.removeItem("screeningChildId");
      sessionStorage.removeItem("screeningChildName");
      sessionStorage.removeItem("screeningChildAge");
      sessionStorage.removeItem("lastScreeningSessionId");
    }, 100);
  };

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      // Validate file type
      if (!file.type.startsWith("video/")) {
        toast.error("Please select a valid video file");
        return;
      }
      
      // Validate file size (max 100MB)
      const maxSize = 100 * 1024 * 1024; // 100MB
      if (file.size > maxSize) {
        toast.error("Video file is too large. Maximum size is 100MB.");
        return;
      }

      setSelectedFile(file);
      setCaptureMode("upload");
      const url = URL.createObjectURL(file);
      setRecordedVideoUrl(url);
      setStep("preview");
    }
  };

  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs.toString().padStart(2, "0")}`;
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      {/* Options Step */}
      {step === "options" && (
        <div className="flex-1 flex flex-col">
          <PageHeader title="Video Screening" showBack />
          
          <div className="flex-1 px-4 py-6">
            {childName && (
              <div className="bg-primary/10 rounded-xl p-4 mb-6">
                <p className="text-sm text-muted-foreground">Screening for</p>
                <p className="text-lg font-bold text-foreground">{childName}</p>
                <p className="text-sm text-muted-foreground">{childAge} months</p>
              </div>
            )}

            <h2 className="text-lg font-semibold text-foreground mb-4">
              Choose Screening Option
            </h2>

            {cameraError && (
              <div className="bg-danger/10 border border-danger/20 rounded-xl p-4 mb-4 flex gap-3">
                <AlertCircle className="w-5 h-5 text-danger shrink-0" />
                <p className="text-sm text-danger">{cameraError}</p>
              </div>
            )}

            <div className="space-y-4">
              {/* Upload Video Option */}
              <Card 
                className="shadow-card cursor-pointer hover:shadow-lg transition-shadow border-2 border-transparent hover:border-primary/30"
                onClick={() => fileInputRef.current?.click()}
              >
                <CardContent className="p-6 flex items-center gap-4">
                  <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
                    <Upload className="w-6 h-6 text-primary" />
                  </div>
                  <div className="flex-1">
                    <h3 className="font-semibold text-foreground">Upload Video</h3>
                    <p className="text-sm text-muted-foreground">
                      Select a pre-recorded video from your device
                    </p>
                  </div>
                  <FileVideo className="w-5 h-5 text-muted-foreground" />
                </CardContent>
              </Card>
              
              <input
                ref={fileInputRef}
                type="file"
                accept="video/*"
                onChange={handleFileSelect}
                className="hidden"
              />

              {/* Live Screening Option */}
              <Card 
                className="shadow-card cursor-pointer hover:shadow-lg transition-shadow border-2 border-transparent hover:border-primary/30"
                onClick={startCamera}
              >
                <CardContent className="p-6 flex items-center gap-4">
                  <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
                    <Camera className="w-6 h-6 text-primary" />
                  </div>
                  <div className="flex-1">
                    <h3 className="font-semibold text-foreground">Live Screening</h3>
                    <p className="text-sm text-muted-foreground">
                      Access camera directly and record as needed
                    </p>
                  </div>
                  <Video className="w-5 h-5 text-muted-foreground" />
                </CardContent>
              </Card>
            </div>

            <div className="mt-8 p-4 bg-muted/50 rounded-xl">
              <p className="text-sm font-semibold text-foreground mb-2">Recording Tips:</p>
              <ul className="space-y-1 text-sm text-muted-foreground">
                <li>• Position child 2 feet from camera</li>
                <li>• Ensure good lighting</li>
                <li>• Follow left/right cues on screen</li>
                <li>• Keep the child engaged</li>
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* Camera Step */}
      {step === "camera" && (
        <div className="flex-1 flex flex-col">
          <div className="flex items-center justify-between px-4 py-4 border-b">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                if (videoRef.current?.srcObject) {
                  const stream = videoRef.current.srcObject as MediaStream;
                  stream.getTracks().forEach(track => track.stop());
                }
                stopCaptureStream();
                setCaptureMode(null);
                setStep("options");
              }}
            >
              <ArrowLeft className="w-4 h-4 mr-2" />
              Cancel
            </Button>
            <span className="text-sm font-semibold">Ready for Live Screening</span>
            <div className="w-20" />
          </div>

          <div className="flex-1 flex flex-col items-center justify-center p-4 bg-black">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full max-w-2xl rounded-lg"
            />
          </div>

          <div className="p-6 bg-background">
            <Button
              onClick={startRecording}
              className="w-full h-14 text-base font-semibold"
            >
              <Camera className="w-5 h-5 mr-2" />
              Start Live Screening
            </Button>
          </div>
        </div>
      )}

      {/* Recording Step */}
      {step === "recording" && (
        <div className="flex-1 flex flex-col">
          <div className="flex items-center justify-center px-4 py-4 border-b bg-danger">
            <div className="flex items-center gap-2 text-white">
              <div className="w-3 h-3 rounded-full bg-white animate-pulse" />
              <span className="text-sm font-semibold">Recording</span>
              <span className="text-sm">{formatTime(recordingTime)}</span>
            </div>
          </div>

          <div className="flex-1 flex flex-col items-center justify-center p-4 bg-black relative">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full max-w-2xl rounded-lg"
            />

            {/* Audio Cue Indicators */}
            {currentCue && (
              <div className="absolute inset-0 flex items-center justify-between px-8 pointer-events-none">
                {currentCue === "left" && (
                  <div className="bg-primary text-white px-6 py-3 rounded-full shadow-lg animate-pulse">
                    <ArrowLeft className="w-8 h-8" />
                  </div>
                )}
                <div />
                {currentCue === "right" && (
                  <div className="bg-primary text-white px-6 py-3 rounded-full shadow-lg animate-pulse">
                    <ArrowRight className="w-8 h-8" />
                  </div>
                )}
              </div>
            )}

            <div className="absolute bottom-4 left-4 right-4">
              <div className="h-2 bg-white/20 rounded-full overflow-hidden">
                <div className="h-full bg-primary animate-pulse" />
              </div>
            </div>
          </div>

          <div className="p-6 bg-background">
            <Button
              onClick={stopRecording}
              variant="destructive"
              className="w-full h-14 text-base font-semibold"
            >
              <Square className="w-5 h-5 mr-2" />
              Stop Recording
            </Button>
          </div>
        </div>
      )}

      {/* Preview Step */}
      {step === "preview" && recordedVideoUrl && (
        <div className="flex-1 flex flex-col">
          <PageHeader
            title={captureMode === "upload" ? "Review Video" : "Review Recording"}
            showBack={false}
          />

          <div className="flex-1 flex flex-col items-center justify-center p-4 bg-black">
            <video
              src={recordedVideoUrl}
              controls
              className="w-full max-w-2xl rounded-lg"
            />
          </div>

          <div className="p-6 bg-background space-y-3">
            <Button
              onClick={uploadVideo}
              className="w-full h-14 text-base font-semibold"
            >
              <Upload className="w-5 h-5 mr-2" />
              Analyze Video
            </Button>
            <Button
              onClick={retake}
              variant="outline"
              className="w-full h-12"
            >
              <RotateCcw className="w-4 h-4 mr-2" />
              Choose Different Option
            </Button>
          </div>
        </div>
      )}

      {/* Uploading Step */}
      {step === "uploading" && (
        <div className="flex-1 flex flex-col items-center justify-center p-8">
          <Loader className="w-16 h-16 text-primary mb-4" />
          <h2 className="text-2xl font-bold text-foreground mb-2">Uploading Video</h2>
          <p className="text-muted-foreground mb-6 text-center">
            Please wait while we upload your video...
          </p>
          <div className="w-full max-w-md">
            <div className="h-2 bg-muted rounded-full overflow-hidden">
              <div 
                className="h-full bg-primary transition-all duration-300"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
            <p className="text-sm text-center text-muted-foreground mt-2">
              {uploadProgress}%
            </p>
          </div>
        </div>
      )}

      {/* Analyzing Step */}
      {step === "analyzing" && (
        <div className="flex-1 flex flex-col items-center justify-center p-8">
          <Loader className="w-16 h-16 text-primary mb-4" />
          <h2 className="text-2xl font-bold text-foreground mb-2">Analyzing Video</h2>
          <p className="text-muted-foreground text-center">
            Our AI is analyzing the child's responses. This usually takes 30-60 seconds.
          </p>
        </div>
      )}

      {/* Complete Step */}
      {step === "complete" && (
        <div className="flex-1 flex flex-col items-center justify-center p-8">
          <div className="w-20 h-20 rounded-full bg-success/10 flex items-center justify-center mb-4">
            <Check className="w-10 h-10 text-success" />
          </div>
          <h2 className="text-2xl font-bold text-foreground mb-2">Screening Complete!</h2>
          <p className="text-muted-foreground text-center mb-8">
            The video has been successfully uploaded and analyzed.
          </p>
          <Button
            onClick={handleComplete}
            className="w-full max-w-md h-14 text-base font-semibold"
          >
            Back to Dashboard
          </Button>
        </div>
      )}
    </div>
  );
}
