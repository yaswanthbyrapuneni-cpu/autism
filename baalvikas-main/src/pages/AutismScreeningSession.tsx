import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Loader } from "@/components/ui/loader";
import {
  Video,
  Upload,
  Camera,
  Square,
  RotateCcw,
  ArrowLeft,
  ArrowRight,
  CheckCircle,
  AlertCircle,
  Clock,
  FileVideo,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";

// ---------------------------------------------------------------------------
// Protocol definition — 7 tasks (protocol v1.0)
// ---------------------------------------------------------------------------
interface Task {
  id: string;
  name: string;               // matches backend task_name
  label: string;              // display label
  instruction: string;        // what the teacher/caregiver does
  duration?: number;          // optional hint, not enforced
  trials?: number;            // number of trials (shown as sub-counter)
  trialInstruction?: string;  // what to do each trial
}

const PROTOCOL_TASKS: Task[] = [
  {
    id: "warmup",
    name: "warmup",
    label: "Warm-Up Play",
    instruction:
      "Let the child play freely with the toys in front of them. Do not prompt or direct. Just observe.",
    duration: 60,
  },
  {
    id: "response_to_name",
    name: "response_to_name",
    label: "Response to Name",
    instruction:
      "Call the child's name clearly once. Wait 4 seconds. Do not repeat. Complete 5 trials.",
    duration: 40,
    trials: 5,
    trialInstruction: "Call name once, wait 4 seconds",
  },
  {
    id: "joint_attention",
    name: "joint_attention",
    label: "Joint Attention",
    instruction:
      "Point clearly to an object across the room. Say 'Look!' and wait 3 seconds. Do 3 different objects.",
    duration: 30,
    trials: 3,
    trialInstruction: "Point to object, say 'Look!', wait 3 seconds",
  },
  {
    id: "imitation",
    name: "imitation",
    label: "Imitation",
    instruction:
      "Do each action slowly and clearly. Say 'Do this!' and wait 5 seconds. Actions: clap, wave, tap table.",
    duration: 40,
    trials: 3,
    trialInstruction: "Show action, say 'Do this!', wait 5 seconds",
  },
  {
    id: "turn_taking",
    name: "turn_taking",
    label: "Turn-Taking",
    instruction:
      "Roll a ball to the child and say 'Your turn'. Wait for them to roll back. Say 'My turn' and repeat.",
    duration: 75,
  },
  {
    id: "speech_prompts",
    name: "speech_prompts",
    label: "Speech Prompts",
    instruction:
      "Hold up objects one at a time. Ask 'What is this?', 'Show me the...', 'Tell me about this'. Wait 5 seconds for each.",
    duration: 75,
  },
  {
    id: "transition",
    name: "transition",
    label: "Transition",
    instruction:
      "Say 'Now we are going to stop and try something new.' Remove current toy and offer a different one. Observe the child's reaction.",
    duration: 45,
  },
];

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
type ScreeningStep =
  | "options"
  | "setup"
  | "camera"
  | "task"
  | "between_tasks"
  | "uploading"
  | "analyzing"
  | "complete";

interface TaskExecution {
  task_name: string;
  task_number: number;
  start_time: number;       // seconds from video start
  end_time: number;
  trial_data: { trials: TrialRecord[] };
}

interface TrialRecord {
  trial: number;
  prompt_time: number;      // seconds from video start
}

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------
export default function AutismScreeningSession() {
  const navigate = useNavigate();

  // From session storage — set by NewScreening.tsx before routing here
  const childId   = sessionStorage.getItem("screeningChildId") || "";
  const childName = sessionStorage.getItem("screeningChildName") || "";
  const childAge  = parseInt(sessionStorage.getItem("screeningChildAge") || "36");

  // Screen state
  const [step, setStep]           = useState<ScreeningStep>("options");
  const [captureMode, setCaptureMode] = useState<"live" | "upload" | null>(null);

  // Task tracking
  const [taskIndex, setTaskIndex]           = useState(0);
  const [currentTrial, setCurrentTrial]     = useState(0);
  const [taskExecutions, setTaskExecutions] = useState<TaskExecution[]>([]);

  // Recording
  const videoRef         = useRef<HTMLVideoElement>(null);
  const streamRef        = useRef<MediaStream | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef        = useRef<Blob[]>([]);
  const recordingStartRef= useRef<number>(0);   // Date.now() when recording started

  const [isRecording, setIsRecording]     = useState(false);
  const [totalRecordingTime, setTotalRecordingTime] = useState(0);
  const [uploadProgress, setUploadProgress] = useState(0);

  // File upload mode
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);


  const currentTask = PROTOCOL_TASKS[taskIndex];
  const progress    = ((taskIndex) / PROTOCOL_TASKS.length) * 100;

  // ── Recording elapsed time ────────────────────────────────────────────
  useEffect(() => {
    if (step !== "task" || !isRecording) return;
    const interval = setInterval(() => {
      setTotalRecordingTime((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(interval);
  }, [step, isRecording]);

  // ── Camera stream → video element ───────────────────────────────────
  useEffect(() => {
    if ((step === "camera" || step === "task") && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
    }
  }, [step]);

  // ── Cleanup on unmount ────────────────────────────────────────────────
  useEffect(() => {
    return () => stopCameraStream();
  }, []);

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------
  const secondsFromStart = () =>
    recordingStartRef.current
      ? (Date.now() - recordingStartRef.current) / 1000
      : 0;

  const formatTime = (s: number) => {
    const m = Math.floor(s / 60);
    const sec = s % 60;
    return `${m}:${sec.toString().padStart(2, "0")}`;
  };

  const stopCameraStream = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
  };


  // ---------------------------------------------------------------------------
  // Camera / recording
  // ---------------------------------------------------------------------------
  const startCamera = async () => {
    try {
      setCaptureMode("live");
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: true,
      });
      streamRef.current = stream;
      setStep("camera");
    } catch {
      toast.error("Camera access denied. Please allow camera permissions.");
    }
  };

  const startRecording = () => {
    const stream = streamRef.current;
    if (!stream) return;

    chunksRef.current = [];
    setTotalRecordingTime(0);

    const mimeType = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm", "video/mp4"]
      .find((m) => MediaRecorder.isTypeSupported(m));

    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);

    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunksRef.current.push(e.data);
    };

    recorder.start(500);
    mediaRecorderRef.current = recorder;
    recordingStartRef.current = Date.now();
    setIsRecording(true);
  };

  const stopRecording = (): Promise<Blob> => {
    return new Promise((resolve) => {
      const recorder = mediaRecorderRef.current;
      if (!recorder) return;

      recorder.onstop = () => {
        const type = chunksRef.current[0]?.type || "video/webm";
        const blob = new Blob(chunksRef.current, { type });
        resolve(blob);
      };
      recorder.stop();
      setIsRecording(false);
      stopCameraStream();
    });
  };

  // ---------------------------------------------------------------------------
  // Task flow
  // ---------------------------------------------------------------------------
  const _beginTask = (index: number) => {
    setTaskIndex(index);
    setCurrentTrial(0);
  };

  const recordTrialTimestamp = () => {
    const t = secondsFromStart();
    const nextTrial = currentTrial + 1;
    setCurrentTrial(nextTrial);

    setTaskExecutions((prev) => {
      const updated = [...prev];
      const current = updated[taskIndex];
      if (current) {
        current.trial_data.trials.push({ trial: nextTrial, prompt_time: t });
      }
      return updated;
    });
  };

  const completeCurrentTask = () => {
    const endTime = secondsFromStart();

    setTaskExecutions((prev) => {
      const updated = [...prev];
      if (updated[taskIndex]) {
        updated[taskIndex].end_time = endTime;
      }
      return updated;
    });

    const nextIndex = taskIndex + 1;

    if (nextIndex >= PROTOCOL_TASKS.length) {
      // All tasks done — end recording
      finishProtocol();
    } else {
      setStep("between_tasks");
    }
  };

  const moveToNextTask = () => {
    const nextIndex = taskIndex + 1;
    const startTime = secondsFromStart();

    setTaskExecutions((prev) => [
      ...prev,
      {
        task_name:   PROTOCOL_TASKS[nextIndex].name,
        task_number: nextIndex + 1,
        start_time:  startTime,
        end_time:    startTime,             // will be updated on complete
        trial_data:  { trials: [] },
      },
    ]);

    _beginTask(nextIndex);
    setStep("task");
  };

  const finishProtocol = async () => {
    const blob = await stopRecording();
    setStep("uploading");
    await submitSession(blob);
  };

  // ---------------------------------------------------------------------------
  // File upload mode
  // ---------------------------------------------------------------------------
  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith("video/")) {
      toast.error("Please select a video file");
      return;
    }

    setSelectedFile(file);
    setCaptureMode("upload");

    // For uploaded files, generate synthetic task timestamps spread across duration
    // The teacher fills out a simple form — here we create placeholder executions
    // Frontend note: in a future version, show a timeline editor for file uploads
    const blob = new Blob([file], { type: file.type });
    setStep("uploading");
    submitSession(blob, true);
  };

  // ---------------------------------------------------------------------------
  // API calls
  // ---------------------------------------------------------------------------
  const submitSession = async (videoBlob: Blob, isUpload = false) => {
    try {
      if (!childId) {
        toast.error("Missing child information. Please go back and try again.");
        navigate("/screening/new");
        return;
      }

      setStep("uploading");

      // Step 1: Create session
      const workerId = localStorage.getItem("worker_id") || "current";
      const sessionForm = new FormData();
      sessionForm.append("child_id",   childId);
      sessionForm.append("worker_id",  workerId);
      sessionForm.append("age_months", String(childAge));
      sessionForm.append("source",     isUpload ? "upload" : "live");

      const sessionRes = await api.post("/api/autism-screening/sessions", sessionForm, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      const sessionPayload = (sessionRes as any)?.data ?? sessionRes;
      const sessionId: string = sessionPayload.session_id;

      setUploadProgress(20);

      // Step 2: Analyze — upload video + task executions
      const analyzeForm = new FormData();
      analyzeForm.append("video", videoBlob, `screening_${sessionId}.webm`);
      analyzeForm.append("task_executions", JSON.stringify(
        isUpload ? _generatePlaceholderTasks() : taskExecutions
      ));

      setStep("analyzing");

      const analyzeRes = await api.post(
        `/api/autism-screening/sessions/${sessionId}/analyze`,
        analyzeForm,
        {
          headers: { "Content-Type": "multipart/form-data" },
          onUploadProgress: (e) => {
            if (e.total) {
              setUploadProgress(20 + Math.round((e.loaded / e.total) * 60));
            }
          },
          timeout: 1_800_000, // 30 min — long analyses can exceed 10 min
        }
      );

      setUploadProgress(100);

      // Store session_id for results page
      sessionStorage.setItem("autismSessionId", sessionId);

      toast.success("Screening complete!");
      navigate(`/autism-results/${sessionId}`);
    } catch (error: any) {
      console.error("Autism screening submission failed:", error);
      const detail = error?.response?.data?.detail;
      const msg = typeof detail === "string"
        ? detail
        : detail?.message || "Submission failed. Please try again.";
      toast.error(msg);
      setStep("options");
    }
  };

  // Placeholder tasks for uploaded videos — evenly spaced
  const _generatePlaceholderTasks = (): TaskExecution[] => {
    let offset = 0;
    return PROTOCOL_TASKS.map((t, i) => {
      const dur = t.duration ?? 60;   // fallback 60s if not set
      const exec: TaskExecution = {
        task_name:   t.name,
        task_number: i + 1,
        start_time:  offset,
        end_time:    offset + dur,
        trial_data:  { trials: [] },
      };
      offset += dur + 5;
      return exec;
    });
  };

  // ============================================================
  // RENDER
  // ============================================================
  return (
    <div className="min-h-screen bg-background flex flex-col">
      <PageHeader title="Autism Screening" showBack onBack={() => navigate("/children")} />

      {/* ── Options ── */}
      {step === "options" && (
        <div className="flex-1 p-6 space-y-4">
          <div className="text-center mb-6">
            <h2 className="text-xl font-bold">Start Screening</h2>
            {childName && (
              <p className="text-muted-foreground mt-1">Child: {childName}</p>
            )}
            <p className="text-sm text-muted-foreground mt-2">
              8–12 minute guided protocol • 7 tasks
            </p>
          </div>

          {/* Setup checklist */}
          <Card>
            <CardContent className="p-4 space-y-2">
              <p className="font-semibold text-sm mb-3">Before you start:</p>
              {[
                "Quiet room — TV and fans off",
                "Good lighting — face clearly visible",
                "Camera at child eye level",
                "Familiar toys ready (ball, blocks, book)",
              ].map((item) => (
                <div key={item} className="flex items-center gap-2 text-sm text-muted-foreground">
                  <CheckCircle className="w-4 h-4 text-green-500 shrink-0" />
                  {item}
                </div>
              ))}
            </CardContent>
          </Card>

          {/* Mode selection */}
          <Card
            className="cursor-pointer hover:border-primary border-2 border-transparent transition-colors"
            onClick={startCamera}
          >
            <CardContent className="p-5 flex items-center gap-4">
              <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
                <Camera className="w-6 h-6 text-primary" />
              </div>
              <div className="flex-1">
                <p className="font-semibold">Live Screening</p>
                <p className="text-sm text-muted-foreground">
                  Record directly using camera — app guides you task by task
                </p>
              </div>
              <ArrowRight className="w-5 h-5 text-muted-foreground" />
            </CardContent>
          </Card>

          <Card
            className="cursor-pointer hover:border-primary border-2 border-transparent transition-colors"
            onClick={() => fileInputRef.current?.click()}
          >
            <CardContent className="p-5 flex items-center gap-4">
              <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
                <Upload className="w-6 h-6 text-primary" />
              </div>
              <div className="flex-1">
                <p className="font-semibold">Upload Video</p>
                <p className="text-sm text-muted-foreground">
                  Upload a previously recorded screening video
                </p>
              </div>
              <FileVideo className="w-5 h-5 text-muted-foreground" />
            </CardContent>
          </Card>

          <input
            ref={fileInputRef}
            type="file"
            accept="video/*"
            className="hidden"
            onChange={handleFileSelect}
          />

          <p className="text-xs text-center text-muted-foreground pt-2">
            Video is processed securely and deleted immediately after analysis.
            No video is stored.
          </p>
        </div>
      )}

      {/* ── Camera ready ── */}
      {step === "camera" && (
        <div className="flex-1 flex flex-col">
          <div className="flex-1 bg-black relative">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover"
            />
            <div className="absolute top-4 left-4 bg-black/60 text-white text-xs px-3 py-1 rounded-full">
              Check framing — child's face should be clearly visible
            </div>
          </div>
          <div className="p-6 space-y-3">
            <Button
              className="w-full h-14 text-base font-semibold"
              onClick={() => {
                setTaskExecutions([
                  {
                    task_name:   PROTOCOL_TASKS[0].name,
                    task_number: 1,
                    start_time:  0,
                    end_time:    0,
                    trial_data:  { trials: [] },
                  },
                ]);
                setTaskIndex(0);
                setCurrentTrial(0);
                startRecording();
                setStep("task");
              }}
            >
              <Video className="w-5 h-5 mr-2" />
              Start Protocol
            </Button>
            <Button
              variant="outline"
              className="w-full"
              onClick={() => {
                stopCameraStream();
                setCaptureMode(null);
                setStep("options");
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      )}

      {/* ── Active task ── */}
      {step === "task" && currentTask && (
        <div className="flex-1 flex flex-col">
          {/* Progress bar */}
          <div className="px-4 pt-3 pb-1">
            <div className="flex justify-between text-xs text-muted-foreground mb-1">
              <span>Task {taskIndex + 1} of {PROTOCOL_TASKS.length}</span>
              <span>REC {formatTime(totalRecordingTime)}</span>
            </div>
            <Progress value={(taskIndex / PROTOCOL_TASKS.length) * 100} />
          </div>

          {/* Camera feed */}
          <div className="flex-1 bg-black relative">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover"
            />

            {/* Recording indicator */}
            <div className="absolute top-3 right-3 flex items-center gap-2 bg-black/60 text-white text-xs px-3 py-1 rounded-full">
              <div className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
              REC {formatTime(totalRecordingTime)}
            </div>

            {/* Task name overlay */}
            <div className="absolute bottom-3 left-3 right-3 bg-black/70 text-white rounded-xl p-3">
              <p className="font-semibold text-sm">{currentTask.label}</p>
              <p className="text-xs opacity-80 mt-0.5">{currentTask.instruction}</p>
            </div>
          </div>

          {/* Controls */}
          <div className="p-4 space-y-3 bg-background">
            {/* Trial counter + tap */}
            {currentTask.trials && (
              <div className="flex items-center justify-between bg-muted rounded-xl px-4 py-3">
                <div>
                  <p className="text-sm font-semibold">
                    Trial {Math.min(currentTrial + 1, currentTask.trials)} of {currentTask.trials}
                  </p>
                  <p className="text-xs text-muted-foreground">{currentTask.trialInstruction}</p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={recordTrialTimestamp}
                  disabled={currentTrial >= currentTask.trials}
                >
                  <Clock className="w-4 h-4 mr-1" />
                  Mark Trial
                </Button>
              </div>
            )}

            <Button
              className="w-full h-12 font-semibold"
              onClick={completeCurrentTask}
            >
              {taskIndex < PROTOCOL_TASKS.length - 1
                ? `Complete Task → Next: ${PROTOCOL_TASKS[taskIndex + 1].label}`
                : "Complete Final Task"}
            </Button>
          </div>
        </div>
      )}

      {/* ── Between tasks ── */}
      {step === "between_tasks" && (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
          <CheckCircle className="w-16 h-16 text-green-500 mb-4" />
          <h2 className="text-xl font-bold mb-2">
            {PROTOCOL_TASKS[taskIndex].label} Complete
          </h2>
          <p className="text-muted-foreground mb-2 text-sm">
            Task {taskIndex + 1} of {PROTOCOL_TASKS.length} done
          </p>

          <div className="w-full max-w-sm bg-muted rounded-xl p-4 mb-8 text-left">
            <p className="text-xs font-semibold text-muted-foreground uppercase mb-2">Next task</p>
            <p className="font-semibold">{PROTOCOL_TASKS[taskIndex + 1]?.label}</p>
            <p className="text-sm text-muted-foreground mt-1">
              {PROTOCOL_TASKS[taskIndex + 1]?.instruction}
            </p>
          </div>

          <Button className="w-full max-w-sm h-12 font-semibold" onClick={moveToNextTask}>
            Start Next Task
            <ArrowRight className="w-4 h-4 ml-2" />
          </Button>
        </div>
      )}

      {/* ── Uploading ── */}
      {step === "uploading" && (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
          <Loader className="w-16 h-16 text-primary mb-4" />
          <h2 className="text-xl font-bold mb-2">Uploading Video</h2>
          <p className="text-muted-foreground mb-6 text-sm">
            Please keep the app open...
          </p>
          <div className="w-full max-w-sm">
            <Progress value={uploadProgress} />
            <p className="text-xs text-muted-foreground mt-2">{uploadProgress}%</p>
          </div>
        </div>
      )}

      {/* ── Analyzing ── */}
      {step === "analyzing" && (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
          <Loader className="w-16 h-16 text-primary mb-4" />
          <h2 className="text-xl font-bold mb-2">Analyzing Screening</h2>
          <p className="text-muted-foreground text-sm max-w-xs">
            AI is analyzing behavioral signals across all 7 tasks. This takes 2–5 minutes.
          </p>
          <p className="text-xs text-muted-foreground mt-6">
            Video will be permanently deleted after analysis completes.
          </p>
        </div>
      )}
    </div>
  );
}
