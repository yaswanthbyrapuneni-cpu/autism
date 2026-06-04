import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { Card, CardContent } from "@/components/ui/card";
import { Shield, Target, Users, Award } from "lucide-react";

export default function About() {
  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="About" showBack />

      <div className="px-4 mt-4 space-y-4">
        <Card>
          <CardContent className="p-6 text-center">
            <div className="w-20 h-20 bg-primary/10 rounded-2xl flex items-center justify-center mx-auto mb-4">
              <Shield className="w-10 h-10 text-primary" />
            </div>
            <h2 className="text-2xl font-bold mb-2">Baal Vikas</h2>
            <p className="text-muted-foreground mb-4">
              AI-Powered Child Development Screening System
            </p>
            <p className="text-sm text-muted-foreground">Version 2.0.0</p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <h3 className="font-semibold mb-4">About the Project</h3>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Baal Vikas is an innovative AI-powered screening system designed to identify
              developmental delays and high-potential children in Anganwadi centers across
              Andhra Pradesh. Using advanced video analysis and machine learning, we enable
              early detection and intervention for children aged 3-6 years.
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <h3 className="font-semibold mb-4">Key Features</h3>
            <div className="space-y-4">
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center flex-shrink-0">
                  <Target className="w-5 h-5 text-primary" />
                </div>
                <div>
                  <h4 className="font-medium mb-1">AI-Powered Analysis</h4>
                  <p className="text-sm text-muted-foreground">
                    Advanced algorithms analyze video recordings to assess development
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center flex-shrink-0">
                  <Users className="w-5 h-5 text-primary" />
                </div>
                <div>
                  <h4 className="font-medium mb-1">Easy to Use</h4>
                  <p className="text-sm text-muted-foreground">
                    Simple interface designed for Anganwadi workers
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center flex-shrink-0">
                  <Award className="w-5 h-5 text-primary" />
                </div>
                <div>
                  <h4 className="font-medium mb-1">Early Detection</h4>
                  <p className="text-sm text-muted-foreground">
                    Identifies both delays and high potential for timely intervention
                  </p>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <h3 className="font-semibold mb-2">Developed By</h3>
            <p className="text-sm text-muted-foreground mb-4">
              Government of Andhra Pradesh<br />
              Integrated Child Development Services (ICDS)
            </p>
            <p className="text-xs text-muted-foreground">
              © 2026 All rights reserved
            </p>
          </CardContent>
        </Card>
      </div>

      <BottomNav />
    </div>
  );
}