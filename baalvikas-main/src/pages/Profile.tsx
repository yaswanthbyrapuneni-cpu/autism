import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { User, Phone, MapPin, LogOut, Award } from "lucide-react";
import { AuthService } from "@/services";
import { getAuthSession } from "@/lib/auth";
import { toast } from "sonner";

export default function Profile() {
  const navigate = useNavigate();
  const [session, setSession] = useState<any>(null);
  const [stats, setStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadProfile();
  }, []);

  const loadProfile = async () => {
    try {
      setLoading(true);
      const authSession = getAuthSession();
      setSession(authSession);

      try {
        const profile = await AuthService.getProfile();
        setStats(profile);
      } catch (error) {
        console.log("Profile stats not available");
      }
    } catch (error) {
      toast.error("Failed to load profile");
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = async () => {
    try {
      await AuthService.logout();
      toast.success("Logged out successfully");
      navigate("/");
    } catch (error) {
      toast.error("Logout failed");
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading profile...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Profile" />

      <div className="px-4 mt-4 space-y-4">
        <Card>
          <CardContent className="p-6">
            <div className="flex items-center gap-4 mb-6">
              <div className="w-20 h-20 bg-primary/10 rounded-full flex items-center justify-center">
                <User className="w-10 h-10 text-primary" />
              </div>
              <div>
                <h2 className="text-xl font-bold">{session?.worker_name}</h2>
                <p className="text-sm text-muted-foreground">Anganwadi Worker</p>
              </div>
            </div>

            <div className="space-y-3">
              <div className="flex items-center gap-3 text-sm">
                <Phone className="w-4 h-4 text-muted-foreground" />
                <span>{session?.phone}</span>
              </div>
              <div className="flex items-center gap-3 text-sm">
                <MapPin className="w-4 h-4 text-muted-foreground" />
                <span>{session?.center_name || "AWC Vijayawada - 12"}</span>
              </div>
            </div>
          </CardContent>
        </Card>

        {stats && (
          <Card>
            <CardContent className="p-6">
              <h3 className="font-semibold mb-4 flex items-center gap-2">
                <Award className="w-5 h-5 text-primary" />
                Statistics
              </h3>
              <div className="grid grid-cols-2 gap-4">
                <div className="text-center p-4 bg-muted rounded-lg">
                  <p className="text-2xl font-bold text-primary">
                    {stats.total_screenings || 0}
                  </p>
                  <p className="text-xs text-muted-foreground">Total Screenings</p>
                </div>
                <div className="text-center p-4 bg-muted rounded-lg">
                  <p className="text-2xl font-bold text-primary">
                    {stats.pending_followups || 0}
                  </p>
                  <p className="text-xs text-muted-foreground">Pending Follow-ups</p>
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        <Button
          onClick={handleLogout}
          variant="destructive"
          fullWidth
          size="lg"
          className="gap-2"
        >
          <LogOut className="w-5 h-5" />
          Logout
        </Button>
      </div>

      <BottomNav />
    </div>
  );
}