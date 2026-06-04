// Mock data for development
export interface Child {
  id: string;
  name: string;
  age: string;
  ageMonths: number;
  gender: "M" | "F";
  parentName: string;
  parentPhone: string;
  address: string;
  lastScreening?: string;
  lastScore?: number;
  riskLevel?: "low" | "medium" | "high";
  screeningHistory: ScreeningResult[];
}

export interface ScreeningResult {
  id: string;
  date: string;
  score: number;
  riskLevel: "low" | "medium" | "high";
  videoUrl?: string;
  details: {
    visualTracking: number;
    motorSkills: number;
    socialResponse: number;
    languageSkills: number;
  };
  recommendations: string[];
  speechScore?: number;
  attentionScore?: number;
  hearingScore?: number;
  expressionScore?: number;
  predictionMethod?: "ML_MODEL" | "RULE_BASED";
  recommendationsDoctor?: string;
}

export interface User {
  id: string;
  name: string;
  phone: string;
  role: string;
  anganwadiCenter: string;
  district: string;
  totalChildren: number;
}

export interface FollowUp {
  id: string;
  childId: string;
  childName: string;
  dueDate: string;
  status: "pending" | "completed" | "overdue";
  reason: string;
  notes?: string;
}

// Mock user
export const mockUser: User = {
  id: "u1",
  name: "Lakshmi Devi",
  phone: "+91 98765 43210",
  role: "Anganwadi Worker",
  anganwadiCenter: "AWC Vijayawada - 12",
  district: "Krishna District",
  totalChildren: 45,
};

// Mock children data
export const mockChildren: Child[] = [
  {
    id: "c1",
    name: "Ravi Kumar",
    age: "4 years 2 months",
    ageMonths: 50,
    gender: "M",
    parentName: "Venkata Rao",
    parentPhone: "+91 98765 11111",
    address: "Village Kondapalli, Krishna District",
    lastScreening: "Jan 15, 2026",
    lastScore: 85,
    riskLevel: "low",
    screeningHistory: [
      {
        id: "s1",
        date: "Jan 15, 2026",
        score: 85,
        riskLevel: "low",
        details: {
          visualTracking: 90,
          motorSkills: 82,
          socialResponse: 88,
          languageSkills: 80,
        },
        recommendations: [
          "Continue regular activities",
          "Encourage more verbal interaction",
        ],
      },
      {
        id: "s2",
        date: "Oct 10, 2025",
        score: 78,
        riskLevel: "low",
        details: {
          visualTracking: 85,
          motorSkills: 75,
          socialResponse: 80,
          languageSkills: 72,
        },
        recommendations: [
          "Practice fine motor activities",
          "Read stories daily",
        ],
      },
    ],
  },
  {
    id: "c2",
    name: "Priya Lakshmi",
    age: "3 years 8 months",
    ageMonths: 44,
    gender: "F",
    parentName: "Sita Devi",
    parentPhone: "+91 98765 22222",
    address: "Village Machilipatnam, Krishna District",
    lastScreening: "Jan 20, 2026",
    lastScore: 62,
    riskLevel: "medium",
    screeningHistory: [
      {
        id: "s3",
        date: "Jan 20, 2026",
        score: 62,
        riskLevel: "medium",
        details: {
          visualTracking: 70,
          motorSkills: 58,
          socialResponse: 65,
          languageSkills: 55,
        },
        recommendations: [
          "Schedule follow-up in 2 weeks",
          "Practice eye contact games",
          "Consult ASHA worker if no improvement",
        ],
      },
    ],
  },
  {
    id: "c3",
    name: "Arjun Reddy",
    age: "5 years 1 month",
    ageMonths: 61,
    gender: "M",
    parentName: "Ramesh Reddy",
    parentPhone: "+91 98765 33333",
    address: "Village Gudivada, Krishna District",
    lastScreening: "Dec 5, 2025",
    lastScore: 42,
    riskLevel: "high",
    screeningHistory: [
      {
        id: "s4",
        date: "Dec 5, 2025",
        score: 42,
        riskLevel: "high",
        details: {
          visualTracking: 45,
          motorSkills: 40,
          socialResponse: 38,
          languageSkills: 45,
        },
        recommendations: [
          "Urgent: Refer to PHC for assessment",
          "Contact CDPO immediately",
          "Schedule home visit within 1 week",
        ],
      },
    ],
  },
  {
    id: "c4",
    name: "Kavya Sri",
    age: "4 years 6 months",
    ageMonths: 54,
    gender: "F",
    parentName: "Padma Devi",
    parentPhone: "+91 98765 44444",
    address: "Village Nuzvid, Krishna District",
    lastScreening: "Jan 25, 2026",
    lastScore: 91,
    riskLevel: "low",
    screeningHistory: [
      {
        id: "s5",
        date: "Jan 25, 2026",
        score: 91,
        riskLevel: "low",
        details: {
          visualTracking: 95,
          motorSkills: 88,
          socialResponse: 92,
          languageSkills: 89,
        },
        recommendations: [
          "Excellent progress!",
          "Continue current activities",
        ],
      },
    ],
  },
  {
    id: "c5",
    name: "Sai Krishna",
    age: "3 years 3 months",
    ageMonths: 39,
    gender: "M",
    parentName: "Lakshmi Narayana",
    parentPhone: "+91 98765 55555",
    address: "Village Jaggaiahpet, Krishna District",
    screeningHistory: [],
  },
  {
    id: "c6",
    name: "Divya Bharathi",
    age: "4 years 11 months",
    ageMonths: 59,
    gender: "F",
    parentName: "Bhavani",
    parentPhone: "+91 98765 66666",
    address: "Village Tiruvuru, Krishna District",
    screeningHistory: [],
  },
];

// Mock follow-ups
export const mockFollowUps: FollowUp[] = [
  {
    id: "f1",
    childId: "c2",
    childName: "Priya Lakshmi",
    dueDate: "Feb 3, 2026",
    status: "pending",
    reason: "Medium risk - requires 2-week follow-up",
  },
  {
    id: "f2",
    childId: "c3",
    childName: "Arjun Reddy",
    dueDate: "Jan 28, 2026",
    status: "overdue",
    reason: "High risk - urgent home visit required",
  },
  {
    id: "f3",
    childId: "c1",
    childName: "Ravi Kumar",
    dueDate: "Apr 15, 2026",
    status: "pending",
    reason: "Routine 3-month follow-up",
  },
];

// Dashboard stats
export const dashboardStats = {
  totalChildren: 45,
  screenedThisMonth: 12,
  pendingScreenings: 33,
  highRiskCount: 3,
  mediumRiskCount: 8,
  lowRiskCount: 34,
  followUpsDue: 5,
};
