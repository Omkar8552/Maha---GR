"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { SupportedLanguage } from "@/lib/constants";

export interface Translations {
  // Navigation & Common
  app_title: string;
  app_subtitle: string;
  new_chat: string;
  chat_history: string;
  today: string;
  yesterday: string;
  previous_7_days: string;
  settings: string;
  help: string;
  logout: string;
  demo_user: string;

  // Login Page
  email_username: string;
  email_username_placeholder: string;
  password: string;
  password_placeholder: string;
  forgot_password: string;
  remember_me: string;
  login: string;
  or: string;
  continue_demo_user: string;
  govt_footer: string;

  // Chat Main & Welcome
  welcome_heading: string;
  welcome_subtitle: string;
  input_placeholder: string;
  disclaimer: string;
  stop: string;
  regenerate: string;
  copy: string;
  copied: string;
  listen: string;
  stop_audio: string;
  sources_citations: string;
  related_questions: string;

  // PDF Attachment
  attach_pdf: string;
  remove_attachment: string;
  ready_to_send: string;
  uploading: string;

  // Suggested Questions
  sug_education: string;
  sug_summarize: string;
  sug_eligibility: string;
  sug_dates: string;
  sug_marathi_explain: string;

  // Admin / GR Import
  gr_import_title: string;
  gr_import_desc: string;
  search_portal: string;
  all_departments: string;
  filter_keyword: string;
  filter_date: string;
  gr_code: string;
  gr_date: string;
  department: string;
  import_to_db: string;
  already_indexed: string;
  importing: string;
  import_success: string;
  view_pdf: string;
}

const translations: Record<SupportedLanguage, Translations> = {
  en: {
    app_title: "GR Sarthi",
    app_subtitle: "AI-powered Government Resolution Assistant",
    new_chat: "+ New Chat",
    chat_history: "CHAT HISTORY",
    today: "Today",
    yesterday: "Yesterday",
    previous_7_days: "Previous 7 Days",
    settings: "Settings",
    help: "Help",
    logout: "Logout",
    demo_user: "Demo User",

    email_username: "Email / Username",
    email_username_placeholder: "Enter your email or username",
    password: "Password",
    password_placeholder: "Enter your password",
    forgot_password: "Forgot password?",
    remember_me: "Remember me",
    login: "Login",
    or: "OR",
    continue_demo_user: "Continue as Demo User",
    govt_footer: "Government of Maharashtra · Digital Service",

    welcome_heading: "How can I help you with Maharashtra Government Resolutions?",
    welcome_subtitle: "Ask about any GR, upload documents, or explore government policies.",
    input_placeholder: "Ask about a Maharashtra Government Resolution...",
    disclaimer: "Grounded exclusively in uploaded Maharashtra Government Resolutions.",
    stop: "Stop",
    regenerate: "Regenerate",
    copy: "Copy",
    copied: "Copied",
    listen: "Listen",
    stop_audio: "Stop Audio",
    sources_citations: "Sources & Verified Citations:",
    related_questions: "Related Follow-up Questions:",

    attach_pdf: "Attach PDF",
    remove_attachment: "Remove attachment",
    ready_to_send: "Ready to submit with your question",
    uploading: "Uploading & Indexing...",

    sug_education: "Find GR related to education",
    sug_summarize: "Summarize this Government Resolution",
    sug_eligibility: "Explain eligibility criteria",
    sug_dates: "Find important dates",
    sug_marathi_explain: "Explain this GR in simple Marathi",

    gr_import_title: "Maharashtra Official GR Downloader",
    gr_import_desc: "Browse and import official Government Resolutions from the Maharashtra GR Portal.",
    search_portal: "Search Official Portal",
    all_departments: "-- All Departments --",
    filter_keyword: "Search keywords...",
    filter_date: "Date (DD-MM-YYYY)",
    gr_code: "GR Code",
    gr_date: "GR Date",
    department: "Department",
    import_to_db: "Import to Knowledge Base",
    already_indexed: "Indexed in Database",
    importing: "Importing & Indexing...",
    import_success: "Imported Successfully!",
    view_pdf: "View PDF",
  },
  mr: {
    app_title: "जीआर सारथी",
    app_subtitle: "एआय-संचलित शासन निर्णय सहाय्यक",
    new_chat: "+ नवीन संभाषण",
    chat_history: "संभाषण इतिहास",
    today: "आज",
    yesterday: "काल",
    previous_7_days: "मागील ७ दिवस",
    settings: "सेटिंग्ज",
    help: "मदत",
    logout: "लॉग आउट",
    demo_user: "डेमो वापरकर्ता",

    email_username: "ईमेल / वापरकर्ता नाव",
    email_username_placeholder: "आपला ईमेल किंवा वापरकर्ता नाव टाका",
    password: "पासवर्ड",
    password_placeholder: "आपला पासवर्ड टाका",
    forgot_password: "पासवर्ड विसरलात?",
    remember_me: "माझी आठवण ठेवा",
    login: "लॉग इन करा",
    or: "किंवा",
    continue_demo_user: "डेमो वापरकर्ता म्हणून सुरू ठेवा",
    govt_footer: "महाराष्ट्र शासन · डिजिटल सेवा",

    welcome_heading: "महाराष्ट्र शासन निर्णयांबाबत मी तुम्हाला कशी मदत करू शकतो?",
    welcome_subtitle: "कोणत्याही जीआरबद्दल विचारा, कागदपत्रे अपलोड करा किंवा सरकारी धोरणे समजून घ्या.",
    input_placeholder: "महाराष्ट्र शासन निर्णयाविषयी प्रश्न विचारा...",
    disclaimer: "केवळ अधिकृत महाराष्ट्र शासन निर्णयांच्या आधारे माहिती दिली जाते.",
    stop: "थांबवा",
    regenerate: "पुन्हा तयार करा",
    copy: "कॉपी करा",
    copied: "कॉपी झाले",
    listen: "ऐका",
    stop_audio: "ऑडिओ बंद करा",
    sources_citations: "स्रोत व पडताळलेले संदर्भ (Citations):",
    related_questions: "संबंधित पुढील प्रश्न:",

    attach_pdf: "PDF जोडा",
    remove_attachment: "संलग्नक काढा",
    ready_to_send: "प्रश्नासोबत पाठवण्यासाठी तयार",
    uploading: "अपलोड व इंडेक्सिंग होत आहे...",

    sug_education: "शिक्षणाशी संबंधित शासन निर्णय शोधा",
    sug_summarize: "या शासन निर्णयाचा सारांश द्या",
    sug_eligibility: "पात्रतेचे निकष स्पष्ट करा",
    sug_dates: "महत्त्वाच्या तारखा शोधा",
    sug_marathi_explain: "हा शासन निर्णय सोप्या मराठीत समजावून सांगा",

    gr_import_title: "महाराष्ट्र अधिकृत शासन निर्णय डाउनलोडर",
    gr_import_desc: "अधिकृत शासकीय पोर्टलवरून शासन निर्णय शोधा आणि थेट डेटाबेसमध्ये आयात करा.",
    search_portal: "शासकीय पोर्टलवर शोधा",
    all_departments: "-- सर्व विभाग --",
    filter_keyword: "महत्वाचे शब्द टाका...",
    filter_date: "दिनांक (DD-MM-YYYY)",
    gr_code: "सांकेतांक क्रमांक",
    gr_date: "जी.आर. दिनांक",
    department: "विभाग",
    import_to_db: "नॉलेज बेसमध्ये आयात करा",
    already_indexed: "डेटाबेसमध्ये समाविष्ट आहे",
    importing: "आयात व इंडेक्सिंग सुरू आहे...",
    import_success: "यशस्वीरित्या आयात झाले!",
    view_pdf: "PDF पहा",
  },
  hi: {
    app_title: "जीआर सारथी",
    app_subtitle: "एआई-संचालित सरकारी आदेश सहायक",
    new_chat: "+ नई बातचीत",
    chat_history: "बातचीत इतिहास",
    today: "आज",
    yesterday: "कल",
    previous_7_days: "पिछले ७ दिन",
    settings: "सेटिंग्स",
    help: "सहायता",
    logout: "लॉग आउट",
    demo_user: "डेमो उपयोगकर्ता",

    email_username: "ईमेल / उपयोगकर्ता नाम",
    email_username_placeholder: "अपना ईमेल या उपयोगकर्ता नाम दर्ज करें",
    password: "पासवर्ड",
    password_placeholder: "अपना पासवर्ड दर्ज करें",
    forgot_password: "पासवर्ड भूल गए?",
    remember_me: "मुझे याद रखें",
    login: "लॉग इन करें",
    or: "या",
    continue_demo_user: "डेमो उपयोगकर्ता के रूप में जारी रखें",
    govt_footer: "महाराष्ट्र शासन · डिजिटल सेवा",

    welcome_heading: "महाराष्ट्र सरकारी आदेशों (GR) के संबंध में मैं आपकी क्या सहायता कर सकता हूँ?",
    welcome_subtitle: "किसी भी आदेश के बारे में पूछें, दस्तावेज़ अपलोड करें, या सरकारी नीतियों को समझें।",
    input_placeholder: "महाराष्ट्र सरकारी आदेश के बारे में पूछें...",
    disclaimer: "केवल अधिकृत महाराष्ट्र सरकारी आदेशों के आधार पर जानकारी प्रदान की जाती है।",
    stop: "रोकें",
    regenerate: "पुनः उत्पन्न करें",
    copy: "कॉपी करें",
    copied: "कॉपी हो गया",
    listen: "सुनें",
    stop_audio: "ऑडियो बंद करें",
    sources_citations: "स्रोत और सत्यापित संदर्भ:",
    related_questions: "संबंधित अनुवर्ती प्रश्न:",

    attach_pdf: "PDF संलग्न करें",
    remove_attachment: "संलग्नक हटाएं",
    ready_to_send: "प्रश्न के साथ भेजने के लिए तैयार",
    uploading: "आयात व इंडेक्सिंग जारी है...",

    sug_education: "शिक्षा से संबंधित सरकारी आदेश खोजें",
    sug_summarize: "इस सरकारी आदेश का सारांश प्रस्तुत करें",
    sug_eligibility: "पात्रता मानदंड स्पष्ट करें",
    sug_dates: "महत्वपूर्ण तिथियां खोजें",
    sug_marathi_explain: "इस आदेश को सरल भाषा में समझाएं",

    gr_import_title: "महाराष्ट्र अधिकृत सरकारी आदेश डाउनलोडर",
    gr_import_desc: "आधिकारिक सरकारी पोर्टल से आदेश खोजें और सीधे डेटाबेस में आयात करें।",
    search_portal: "सरकारी पोर्टल पर खोजें",
    all_departments: "-- सभी विभाग --",
    filter_keyword: "मुख्य शब्द खोजें...",
    filter_date: "दिनांक (DD-MM-YYYY)",
    gr_code: "सांकेतांक संख्या",
    gr_date: "आदेश दिनांक",
    department: "विभाग",
    import_to_db: "नॉलेज बेस में आयात करें",
    already_indexed: "डेटाबेस में पहले से मौजूद",
    importing: "आयात और इंडेक्सिंग जारी है...",
    import_success: "सफलतापूर्वक आयात किया गया!",
    view_pdf: "PDF देखें",
  },
};

interface LanguageContextType {
  language: SupportedLanguage;
  setLanguage: (lang: SupportedLanguage) => void;
  t: Translations;
}

const LanguageContext = createContext<LanguageContextType>({
  language: "en",
  setLanguage: () => {},
  t: translations.en,
});

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [language, setLanguageState] = useState<SupportedLanguage>("en");

  useEffect(() => {
    const saved = localStorage.getItem("gr_sarthi_language") as SupportedLanguage;
    if (saved && (saved === "en" || saved === "mr" || saved === "hi")) {
      setLanguageState(saved);
    }
  }, []);

  const setLanguage = (lang: SupportedLanguage) => {
    setLanguageState(lang);
    localStorage.setItem("gr_sarthi_language", lang);
  };

  return (
    <LanguageContext.Provider
      value={{
        language,
        setLanguage,
        t: translations[language] || translations.en,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
};

export const useLanguage = () => useContext(LanguageContext);
