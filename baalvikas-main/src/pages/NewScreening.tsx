import { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { ChildCard } from "@/components/domain/ChildCard";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Search, Users, Plus } from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import type { Child } from "@/types/frontend.types";

type FlowStep = "select_child" | "register";

export default function NewScreening() {
  const navigate = useNavigate();
  const location = useLocation();
  const initialStep: FlowStep = (location.state as any)?.step === "register" ? "register" : "select_child";
  const [step, setStep] = useState<FlowStep>(initialStep);
  const [children, setChildren] = useState<Child[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [registering, setRegistering] = useState(false);

  const [formData, setFormData] = useState({
    name: "",
    age: "",
    gender: "Male",
    parentName: "",
    phoneNumber: "",
    address: "",
  });

  const centerId = localStorage.getItem("center_id") || "";

  useEffect(() => {
    loadChildren();
  }, []);

  const loadChildren = async () => {
    try {
      setLoading(true);
      const data = await ChildrenService.getChildren();
      setChildren(data);
    } catch {
      toast.error("Failed to load children");
    } finally {
      setLoading(false);
    }
  };

  const filteredChildren = children.filter((child) =>
    child.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleSelectChild = (child: Child) => {
    if (child.lastScreening) {
      // Already screened — view their profile/results
      navigate(`/children/${child.id}`);
    } else {
      // Not yet screened — start new screening
      sessionStorage.setItem("screeningChildId", child.id);
      sessionStorage.setItem("screeningChildName", child.name);
      sessionStorage.setItem("screeningChildAge", child.ageMonths.toString());
      navigate("/autism-screening");
    }
  };

  const handleInputChange = (field: string, value: string) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const validateForm = () => {
    if (!formData.name.trim()) { toast.error("Please enter child's name"); return false; }
    const age = parseInt(formData.age);
    if (!age || age < 1 || age > 72) { toast.error("Age must be between 1-72 months"); return false; }
    if (!formData.parentName.trim()) { toast.error("Please enter parent/guardian name"); return false; }
    if (!formData.phoneNumber.trim() || formData.phoneNumber.length !== 10) {
      toast.error("Please enter valid 10-digit phone number"); return false;
    }
    if (!formData.address.trim()) { toast.error("Please enter address"); return false; }
    return true;
  };

  const handleRegisterAndContinue = async () => {
    if (!validateForm()) return;
    if (!centerId) { toast.error("Center ID not found. Please login again."); return; }

    try {
      setRegistering(true);
      const response = await ChildrenService.createChild({
        full_name: formData.name,
        age_months: parseInt(formData.age),
        gender: formData.gender === "Male" ? "M" : "F",
        parent_name: formData.parentName,
        parent_phone: formData.phoneNumber,
        address: formData.address,
        center_id: centerId,
      });

      toast.success("Child registered successfully!");

      sessionStorage.setItem("screeningChildId", response.student_id);
      sessionStorage.setItem("screeningChildName", response.full_name);
      sessionStorage.setItem("screeningChildAge", response.age_months.toString());

      navigate("/autism-screening");
    } catch (error: any) {
      toast.error(error.message || "Failed to register child");
    } finally {
      setRegistering(false);
    }
  };

  // ── STEP 3: Registration Form ────────────────────────────────────────────
  if (step === "register") {
    return (
      <div className="min-h-screen bg-background pb-24">
        <PageHeader
          title="Register Child"
          showBack
          onBack={() => setStep("select_child")}
        />

        <div className="px-4 mt-6 max-w-2xl mx-auto">
          <div className="space-y-6">
            <div>
              <Label htmlFor="name">Child's Name *</Label>
              <Input
                id="name"
                type="text"
                placeholder="Enter child's full name"
                value={formData.name}
                onChange={(e) => handleInputChange("name", e.target.value)}
                className="mt-2"
              />
            </div>

            <div>
              <Label htmlFor="age">Age in Months *</Label>
              <Input
                id="age"
                type="number"
                placeholder="e.g. 44"
                value={formData.age}
                onChange={(e) => handleInputChange("age", e.target.value)}
                className="mt-2"
              />
              <p className="text-xs text-muted-foreground mt-1">
                Enter age in months (1–72 months)
              </p>
            </div>

            <div>
              <Label>Gender *</Label>
              <div className="grid grid-cols-2 gap-3 mt-2">
                <Button
                  type="button"
                  variant={formData.gender === "Male" ? "default" : "outline"}
                  className="w-full"
                  onClick={() => handleInputChange("gender", "Male")}
                >Male</Button>
                <Button
                  type="button"
                  variant={formData.gender === "Female" ? "default" : "outline"}
                  className="w-full"
                  onClick={() => handleInputChange("gender", "Female")}
                >Female</Button>
              </div>
            </div>

            <div>
              <Label htmlFor="parentName">Parent/Guardian Name *</Label>
              <Input
                id="parentName"
                type="text"
                placeholder="Enter parent or guardian name"
                value={formData.parentName}
                onChange={(e) => handleInputChange("parentName", e.target.value)}
                className="mt-2"
              />
            </div>

            <div>
              <Label htmlFor="phoneNumber">Phone Number *</Label>
              <Input
                id="phoneNumber"
                type="tel"
                placeholder="Enter 10-digit phone number"
                value={formData.phoneNumber}
                onChange={(e) => handleInputChange("phoneNumber", e.target.value)}
                maxLength={10}
                className="mt-2"
              />
            </div>

            <div>
              <Label htmlFor="address">Address *</Label>
              <Textarea
                id="address"
                placeholder="Enter complete address"
                value={formData.address}
                onChange={(e) => handleInputChange("address", e.target.value)}
                className="mt-2 min-h-[80px]"
              />
            </div>

            <Button
              onClick={handleRegisterAndContinue}
              disabled={registering}
              className="w-full h-12 text-base font-semibold"
            >
              {registering ? (
                <>
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                  Registering...
                </>
              ) : (
                "Register & Start Screening →"
              )}
            </Button>
          </div>
        </div>
      </div>
    );
  }

  // ── STEP 2: Select Existing Child ────────────────────────────────────────
  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader
        title="New Screening"
        showBack
        onBack={() => navigate(-1)}
      />



      <div className="px-4 mt-3">
        <div className="relative mb-4">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-muted-foreground" />
          <Input
            type="text"
            placeholder="Search children..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-12 h-12"
          />
        </div>

        <Button
          onClick={() => setStep("register")}
          variant="outline"
          className="w-full mb-4 h-12 border-2 border-dashed"
        >
          <Plus className="w-5 h-5 mr-2" />
          Register New Child
        </Button>

        {loading ? (
          <div className="flex justify-center py-8">
            <div className="w-8 h-8 border-4 border-primary border-t-transparent rounded-full animate-spin" />
          </div>
        ) : filteredChildren.length === 0 ? (
          <EmptyState
            icon={Users}
            title="No children found"
            description={
              searchQuery
                ? "Try a different search term"
                : "No children registered yet. Click above to register."
            }
          />
        ) : (
          <div className="space-y-3">
            {filteredChildren.map((child) => (
              <ChildCard
                key={child.id}
                id={child.id}
                name={child.name}
                age={child.age}
                gender={child.gender}
                lastScreening={child.lastScreening}
                riskLevel={child.riskLevel}
                score={child.lastScore}
                onClick={() => handleSelectChild(child)}
              />
            ))}
          </div>
        )}
      </div>

      <BottomNav />
    </div>
  );
}