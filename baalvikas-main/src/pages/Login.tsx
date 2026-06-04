import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Phone, ArrowRight, Shield } from "lucide-react";
import { AuthService } from "@/services";
import { toast } from "sonner";

export default function Login() {
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"phone" | "otp">("phone");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleSendOtp = async () => {
    if (phone.length < 10) return;
    setLoading(true);
    
    try {
      await AuthService.sendOTP(phone);
      toast.success("OTP sent successfully!");
      setStep("otp");
    } catch (error: any) {
      toast.error(error.message || "Failed to send OTP");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async () => {
    if (otp.length < 4) return;
    setLoading(true);
    
    try {
      const session = await AuthService.login(phone, otp);
      toast.success(`Welcome ${session.worker_name}!`);
      navigate("/dashboard");
    } catch (error: any) {
      toast.error(error.message || "Invalid OTP");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      {/* Header */}
      <div className="bg-primary text-primary-foreground px-6 pt-12 pb-16 text-center">
        <div className="w-20 h-20 bg-primary-foreground/20 rounded-2xl flex items-center justify-center mx-auto mb-4">
          <Shield className="w-10 h-10 text-primary-foreground" />
        </div>
        <h1 className="text-3xl font-bold mb-2">Baal Vikas</h1>
        <p className="text-primary-foreground/80 text-lg">
          Child Development Screening
        </p>
      </div>

      {/* Form */}
      <div className="flex-1 bg-card rounded-t-3xl -mt-6 px-6 pt-8">
        <div className="max-w-sm mx-auto">
          {step === "phone" ? (
            <div className="animate-fade-in">
              <h2 className="text-2xl font-bold text-foreground mb-2">
                Welcome Back
              </h2>
              <p className="text-muted-foreground mb-8">
                Enter your phone number to continue
              </p>

              <div className="space-y-4">
                <div className="relative">
                  <Phone className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-muted-foreground" />
                  <Input
                    type="tel"
                    placeholder="Enter phone number"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value.replace(/\D/g, "").slice(0, 10))}
                    className="pl-12 h-14 text-lg"
                    maxLength={10}
                    onKeyDown={(e) => e.key === 'Enter' && phone.length === 10 && handleSendOtp()}
                  />
                </div>

                <Button
                  onClick={handleSendOtp}
                  disabled={phone.length < 10 || loading}
                  fullWidth
                  size="lg"
                  className="gap-2"
                >
                  {loading ? "Sending..." : "Get OTP"}
                  <ArrowRight className="w-5 h-5" />
                </Button>
              </div>
            </div>
          ) : (
            <div className="animate-fade-in">
              <h2 className="text-2xl font-bold text-foreground mb-2">
                Verify OTP
              </h2>
              <p className="text-muted-foreground mb-8">
                Enter the 4-digit code sent to +91 {phone}
              </p>

              <div className="space-y-4">
                <Input
                  type="text"
                  placeholder="Enter OTP"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 4))}
                  className="h-14 text-2xl text-center tracking-[0.5em] font-bold"
                  maxLength={4}
                  onKeyDown={(e) => e.key === 'Enter' && otp.length === 4 && handleVerifyOtp()}
                  autoFocus
                />

                <Button
                  onClick={handleVerifyOtp}
                  disabled={otp.length < 4 || loading}
                  fullWidth
                  size="lg"
                >
                  {loading ? "Verifying..." : "Verify & Continue"}
                </Button>

                <button
                  onClick={() => setStep("phone")}
                  className="w-full text-center text-primary font-medium py-2"
                >
                  Change phone number
                </button>
              </div>
            </div>
          )}

        </div>
      </div>

      {/* Footer */}
      <div className="bg-card px-6 py-4 text-center">
        <p className="text-xs text-muted-foreground">
          Government of Andhra Pradesh • ICDS Program
        </p>
      </div>
    </div>
  );
}
