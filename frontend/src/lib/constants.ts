export type SupportedLanguage = "mr" | "hi" | "en";

export interface LanguageOption {
  code: SupportedLanguage;
  name: string;
  nativeName: string;
  flag: string;
}

export const LANGUAGES: LanguageOption[] = [
  { code: "mr", name: "Marathi", nativeName: "मराठी", flag: "🚩" },
  { code: "hi", name: "Hindi", nativeName: "हिन्दी", flag: "🇮🇳" },
  { code: "en", name: "English", nativeName: "English", flag: "🌐" },
];

export const SUGGESTED_QUESTIONS: Record<SupportedLanguage, string[]> = {
  mr: [
    "मौजे गोलवाडी येथील जमीन कोणत्या कारणासाठी आरक्षित होती?",
    "तांत्रिक महाविद्यालयाचे आरक्षण रद्द झाले आहे का?",
    "जमीन मालकांना कोणत्या दोन अटींचे पालन करावे लागेल?",
    "या शासन आदेशाचा क्रमांक व दिनांक काय आहे?",
    "उच्च न्यायालयाच्या आदेशाचा दिनांक काय आहे?",
    "आरक्षण कोणत्या कायद्याच्या कोणत्या कलमानुसार व्यपगत झाले?",
  ],
  hi: [
    "मौजे गोलवाडी की जमीन किस प्रयोजन के लिए आरक्षित थी?",
    "क्या तकनीकी कॉलेज का आरक्षण रद्द कर दिया गया है?",
    "जमीन मालिकों को किन दो शर्तों का पालन करना होगा?",
    "इस सरकारी आदेश की संख्या और तारीख क्या है?",
    "आरक्षण किस कानून की किस धारा के तहत लैप्स घोषित किया गया?",
  ],
  en: [
    "What is the subject of Government Order TPS-3026/69/CR-300/2026/UD-30?",
    "What was the original reservation for Gut No. 32 (Part), Mouje Golwadi?",
    "What are the two mandatory conditions imposed on the landowners?",
    "Under which legal section was the reservation declared partly lapsed?",
    "What is the High Court writ petition number and order date?",
  ],
};

export const NAV_ITEMS = [
  { label: "Dashboard", href: "/", icon: "LayoutDashboard" },
  { label: "AI Assistant", href: "/chat", icon: "MessageSquare" },
  { label: "Document Explorer", href: "/documents", icon: "FileText" },
  { label: "GR Summarizer", href: "/summarize", icon: "Sparkles" },
  { label: "Compare GRs", href: "/compare", icon: "GitCompare" },
];
