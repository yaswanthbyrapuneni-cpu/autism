import { useState, useRef, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { ArrowLeft, Video, VideoOff, Upload, Play, RotateCcw } from "lucide-react";
import { ScreeningService, ChildrenService } from "@/services";
import { toast } from "sonner";

type ScreeningStep = "instructions" | "recording" | "preview" | "uploading" | "analyzing";

export default function ScreeningSession() {
  const { id } = useParams();
  const navigate = useNavigate();
  const videoRef = useRef<HTMLVideoElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const [step, setStep] = useState<ScreeningStep>("instructions");
  const [isRecording, setIsRecording] = useState(false);
  const [recordingTime, setRecordingTime] = useState(0);
  const [recordedVideoBlob, setRecordedVideoBlob] = useState<Blob | null>(null);
  const [recordedVideoUrl, setRecordedVideoUrl] = useState<string>("");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [childName, setChildName] = useState("");

  const MAX_DURATION = 30;

  useEffect(() => {
    loadChildDetails();
  }, [id]);

  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (isRecording) {
      interval = setInterval(() => {
        setRecordingTime((prev) => {
          if (prev >= MAX_DURATION) {
            stopRecording();
            return prev;
          }
          return prev + 1;
        });
      }, 1000);
    }
    return () => clearInterval(interval);
  }, [isRecording]);

  const loadChildDetails = async () => {
    if (!id) return;
    try {
      const child = await ChildrenService.getChildById(id);
      setChildName(child.name);
    } catch (error) {
      toast.error("Failed to load child details");
    }
  };

  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user" },
        audio: true,
      });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setStep("recording");
    } catch (error) {
      toast.error("Camera access denied");
    }
  };

  const startRecording = () => {
    if (!videoRef.current || !videoRef.current.srcObject) return;

    chunksRef.current = [];
    const stream = videoRef.current.srcObject as MediaStream;
    const mediaRecorder = new MediaRecorder(stream, {
      mimeType: "video/webm;codecs=vp8,opus",
    });

    mediaRecorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        chunksRef.current.push(event.data);
      }
    };

    mediaRecorder.onstop = () => {
      const blob = new Blob(chunksRef.current, { type: "video/webm" });
      setRecordedVideoBlob(blob);
      const url = URL.createObjectURL(blob);
      setRecordedVideoUrl(url);
      setStep("preview");

      const stream = videoRef.current?.srcObject as MediaStream;
      stream?.getTracks().forEach((track) => track.stop());
    };

    mediaRecorderRef.current = mediaRecorder;
    mediaRecorder.start(100);
    setIsRecording(true);
    setRecordingTime(0);
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  const retakeVideo = () => {
    if (recordedVideoUrl) {
      URL.revokeObjectURL(recordedVideoUrl);
    }
    setRecordedVideoBlob(null);
    setRecordedVideoUrl("");
    setRecordingTime(0);
    setStep("instructions");
  };

  const uploadVideo = async () => {
    if (!recordedVideoBlob || !id) return;

    try {
      setStep("uploading");

      const child = await ChildrenService.getChildById(id);
      const cues = ScreeningService.generateStandardCues();

      const result = await ScreeningService.analyzeScreening({
        childId: id,
        ageMonths: child.ageMonths,
        videoBlob: recordedVideoBlob,
        cues: cues,
        onProgress: (progress) => {
          setUploadProgress(progress);
        },
      });

      setStep("analyzing");
      await new Promise((resolve) => setTimeout(resolve, 2000));

      toast.success("Screening completed successfully!");
      navigate(`/results/${result.id}`);
    } catch (error: any) {
      console.error("Upload failed:", error);
      toast.error(error.message || "Failed to upload video");
      setStep("preview");
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      <header className="bg-primary text-primary-foreground px-4 py-4 flex items-center gap-3">
        <button onClick={() => navigate(-1)}>
          <ArrowLeft className="w-6 h-6" />
        </button>
        <div>
          <h1 className="text-lg font-semibold">Screening Session</h1>
          {childName && <p className="text-sm opacity-80">{childName}</p>}
        </div>
      </header>

      <div className="flex-1 flex flex-col">
        {step === "instructions" && (
          <div className="flex-1 flex flex-col items-center justify-center p-6">
            <div className="w-20 h-20 bg-primary/10 rounded-full flex items-center justify-center mb-6">
              <Video className="w-10 h-10 text-primary" />
            </div>
            <h2 className="text-2xl font-bold mb-4">Ready to Start?</h2>
            <ul className="space-y-3 mb-8 text-muted-foreground">
              <li>• Recording will be 30 seconds</li>
              <li>• Audio cues will play automatically</li>
              <li>• Position child in front of camera</li>
              <li>• Ensure good lighting</li>
            </ul>
            <Button onClick={startCamera} size="lg" fullWidth className="max-w-sm">
              <Video className="w-5 h-5 mr-2" />
              Start Camera
            </Button>
          </div>
        )}

        {step === "recording" && (
          <div className="flex-1 flex flex-col">
            <div className="flex-1 bg-black relative">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className="w-full h-full object-cover"
              />
              <div className="absolute top-4 left-4 bg-black/50 text-white px-3 py-1 rounded-full text-sm font-mono">
                {recordingTime}s / {MAX_DURATION}s
              </div>
              {isRecording && (
                <div className="absolute top-4 right-4 w-4 h-4 bg-red-500 rounded-full animate-pulse" />
              )}
            </div>
            <div className="p-6 bg-card">
              {!isRecording ? (
                <Button onClick={startRecording} size="lg" fullWidth variant="action">
                  <Video className="w-5 h-5 mr-2" />
                  Start Recording
                </Button>
              ) : (
                <Button onClick={stopRecording} size="lg" fullWidth variant="destructive">
                  <VideoOff className="w-5 h-5 mr-2" />
                  Stop Recording
                </Button>
              )}
            </div>
          </div>
        )}

        {step === "preview" && (
          <div className="flex-1 flex flex-col">
            <div className="flex-1 bg-black relative">
              <video
                src={recordedVideoUrl}
                controls
                className="w-full h-full object-cover"
              />
            </div>
            <div className="p-6 bg-card space-y-3">
              <Button onClick={uploadVideo} size="lg" fullWidth variant="action">
                <Upload className="w-5 h-5 mr-2" />
                Upload & Analyze
              </Button>
              <Button onClick={retakeVideo} size="lg" fullWidth variant="outline">
                <RotateCcw className="w-5 h-5 mr-2" />
                Retake Video
              </Button>
            </div>
          </div>
        )}

        {(step === "uploading" || step === "analyzing") && (
          <div className="flex-1 flex flex-col items-center justify-center p-6">
            <div className="w-20 h-20 border-4 border-primary border-t-transparent rounded-full animate-spin mb-6" />
            <h2 className="text-2xl font-bold mb-2">
              {step === "uploading" ? "Uploading Video..." : "Analyzing..."}
            </h2>
            {step === "uploading" && (
              <div className="w-full max-w-sm">
                <div className="h-2 bg-muted rounded-full overflow-hidden">
                  <div
                    className="h-full bg-primary transition-all duration-300"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
                <p className="text-center text-sm text-muted-foreground mt-2">
                  {uploadProgress}%
                </p>
              </div>
            )}
            <p className="text-muted-foreground mt-4 text-center">
              {step === "uploading"
                ? "Please wait while we upload the video..."
                : "AI is analyzing the screening..."}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}