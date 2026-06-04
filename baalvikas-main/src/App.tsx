import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route } from "react-router-dom";

// Pages
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import ChildrenList from "./pages/ChildrenList";
import ChildDetail from "./pages/ChildDetail";
import ScreeningSession from "./pages/ScreeningSession";
import NewScreening from "./pages/NewScreening";
import VideoOptions from "./pages/VideoOptions";
import Results from "./pages/Results";
import Followups from "./pages/Followups";
import ScreeningHistory from "./pages/ScreeningHistory";
import Profile from "./pages/Profile";
import Notifications from "./pages/Notifications";
import Settings from "./pages/Settings";
import HelpSupport from "./pages/HelpSupport";
import About from "./pages/About";
import AutismScreeningSession from "./pages/AutismScreeningSession";
import AutismResults from "./pages/AutismResults";
import AutismFollowup from "./pages/AutismFollowup";
import AutismActivityPlan from "./pages/AutismActivityPlan";
import AutismComparison from "./pages/AutismComparison";
import AutismParentReport from "./pages/AutismParentReport";
import AutismScreeningReport from "./pages/AutismScreeningReport";
import NotFound from "./pages/NotFound";

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Login />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/children" element={<ChildrenList />} />
          <Route path="/children/:id" element={<ChildDetail />} />
          <Route path="/screening/new" element={<NewScreening />} />
          <Route path="/screening/video-options" element={<VideoOptions />} />
          <Route path="/screening/:id" element={<ScreeningSession />} />
          <Route path="/results/:sessionId" element={<Results />} />
          <Route path="/history" element={<ScreeningHistory />} />
          <Route path="/followups" element={<Followups />} />
          <Route path="/autism-screening" element={<AutismScreeningSession />} />
          <Route path="/autism-results/:sessionId" element={<AutismResults />} />
          <Route path="/autism-followup/:sessionId" element={<AutismFollowup />} />
          <Route path="/autism-activity-plan/:sessionId" element={<AutismActivityPlan />} />
          <Route path="/autism-compare/:childId" element={<AutismComparison />} />
          <Route path="/autism-report/:sessionId" element={<AutismParentReport />} />
          <Route path="/autism-screening-report/:sessionId" element={<AutismScreeningReport />} />
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/help" element={<HelpSupport />} />
          <Route path="/about" element={<About />} />
          {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;