import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Phone, Mail, MessageCircle, FileText } from "lucide-react";

const faqs = [
  {
    question: "How do I conduct a screening?",
    answer: "Go to 'Start New Screening', select a child, and follow the on-screen instructions to record the video.",
  },
  {
    question: "What if the video upload fails?",
    answer: "Check your internet connection and try again. The video will be saved locally and you can retry upload.",
  },
  {
    question: "How to interpret screening results?",
    answer: "Results are categorized as Low Risk, At Risk, or High Potential. Detailed recommendations are provided for each category.",
  },
  {
    question: "How to schedule follow-ups?",
    answer: "Follow-ups are automatically created for At Risk children. You can view and manage them in the Follow-ups section.",
  },
];

export default function HelpSupport() {
  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Help & Support" showBack />

      <div className="px-4 mt-4 space-y-4">
        <Card>
          <CardContent className="p-6">
            <h3 className="font-semibold mb-4">Contact Support</h3>
            <div className="space-y-3">
              <Button variant="outline" fullWidth className="justify-start gap-3">
                <Phone className="w-5 h-5" />
                <div className="text-left">
                  <p className="font-medium">Call Support</p>
                  <p className="text-sm text-muted-foreground">1800-XXX-XXXX</p>
                </div>
              </Button>
              <Button variant="outline" fullWidth className="justify-start gap-3">
                <Mail className="w-5 h-5" />
                <div className="text-left">
                  <p className="font-medium">Email Support</p>
                  <p className="text-sm text-muted-foreground">support@baalvikas.gov.in</p>
                </div>
              </Button>
              <Button variant="outline" fullWidth className="justify-start gap-3">
                <MessageCircle className="w-5 h-5" />
                <div className="text-left">
                  <p className="font-medium">WhatsApp Support</p>
                  <p className="text-sm text-muted-foreground">+91 XXXXX XXXXX</p>
                </div>
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <h3 className="font-semibold mb-4">Frequently Asked Questions</h3>
            <Accordion type="single" collapsible>
              {faqs.map((faq, index) => (
                <AccordionItem key={index} value={`item-${index}`}>
                  <AccordionTrigger>{faq.question}</AccordionTrigger>
                  <AccordionContent>{faq.answer}</AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <h3 className="font-semibold mb-4">Resources</h3>
            <Button variant="outline" fullWidth className="justify-start gap-3">
              <FileText className="w-5 h-5" />
              User Manual (PDF)
            </Button>
          </CardContent>
        </Card>
      </div>

      <BottomNav />
    </div>
  );
}