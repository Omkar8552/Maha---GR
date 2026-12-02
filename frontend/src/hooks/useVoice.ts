"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { SupportedLanguage } from "@/lib/constants";

export interface VoiceState {
  isRecording: boolean;
  transcript: string;
  interimTranscript: string;
  isPlaying: boolean;
  isPaused: boolean;
  hasPermission: boolean | null;
  errorMessage: string | null;
  supported: boolean;
}

export function useVoice(language: SupportedLanguage = "mr") {
  const [isRecording, setIsRecording] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [interimTranscript, setInterimTranscript] = useState("");
  const [isPlaying, setIsPlaying] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [hasPermission, setHasPermission] = useState<boolean | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [supported, setSupported] = useState(true);

  const recognitionRef = useRef<any>(null);
  const synthRef = useRef<SpeechSynthesis | null>(null);
  const utteranceQueueRef = useRef<SpeechSynthesisUtterance[]>([]);
  const currentUtteranceIndexRef = useRef<number>(0);

  const langCodeMap: Record<SupportedLanguage, string> = {
    mr: "mr-IN",
    hi: "hi-IN",
    en: "en-IN",
  };

  useEffect(() => {
    if (typeof window !== "undefined") {
      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

      if (!SpeechRecognition) {
        setSupported(false);
      }

      if ("speechSynthesis" in window) {
        synthRef.current = window.speechSynthesis;
        // Warm up voices
        window.speechSynthesis.getVoices();
        window.speechSynthesis.onvoiceschanged = () => {
          window.speechSynthesis.getVoices();
        };
      }
    }

    return () => {
      // Cleanup on unmount
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {}
      }
      if (synthRef.current) {
        synthRef.current.cancel();
      }
    };
  }, []);

  // ── Speech-to-Text (Microphone Input) ───────────────────────────────

  const startRecording = useCallback(
    (onInterimOrFinal?: (text: string) => void) => {
      if (typeof window === "undefined") return;

      setErrorMessage(null);

      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

      if (!SpeechRecognition) {
        setErrorMessage("Speech recognition is not supported in this browser. Please use Chrome or Edge.");
        return;
      }

      // Check permission if navigator.permissions is available
      if (navigator.permissions && navigator.permissions.query) {
        navigator.permissions
          .query({ name: "microphone" as PermissionName })
          .then((permission) => {
            if (permission.state === "denied") {
              setHasPermission(false);
              setErrorMessage("Microphone access is blocked. Please enable it in browser settings.");
            } else {
              setHasPermission(true);
            }
          })
          .catch(() => {});
      }

      try {
        if (recognitionRef.current) {
          try {
            recognitionRef.current.abort();
          } catch {}
        }

        const recognition = new SpeechRecognition();
        recognition.lang = langCodeMap[language] || "mr-IN";
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.maxAlternatives = 1;

        let accumulatedFinal = "";

        recognition.onstart = () => {
          setIsRecording(true);
          setTranscript("");
          setInterimTranscript("");
          setHasPermission(true);
        };

        recognition.onresult = (event: any) => {
          let currentInterim = "";

          for (let i = event.resultIndex; i < event.results.length; ++i) {
            const piece = event.results[i][0].transcript;
            if (event.results[i].isFinal) {
              accumulatedFinal += (accumulatedFinal ? " " : "") + piece.trim();
            } else {
              currentInterim += piece;
            }
          }

          const combined = (accumulatedFinal + " " + currentInterim).trim();
          setTranscript(accumulatedFinal);
          setInterimTranscript(currentInterim);

          if (onInterimOrFinal) {
            onInterimOrFinal(combined);
          }
        };

        recognition.onerror = (event: any) => {
          const err = event.error;
          if (err === "no-speech") {
            // Not a fatal error, just silence
            return;
          }
          if (err === "not-allowed" || err === "service-not-allowed") {
            setHasPermission(false);
            setErrorMessage("Microphone permission denied. Please allow microphone access.");
          } else if (err === "network") {
            setErrorMessage("Speech recognition network error. Check your connection.");
          } else {
            setErrorMessage(`Voice input error: ${err}`);
          }
          setIsRecording(false);
        };

        recognition.onend = () => {
          setIsRecording(false);
        };

        recognitionRef.current = recognition;
        recognition.start();
      } catch (e: any) {
        console.error("Failed to start speech recognition:", e);
        setErrorMessage("Could not initialize microphone. Please check permissions.");
        setIsRecording(false);
      }
    },
    [language]
  );

  const stopRecording = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {}
      setIsRecording(false);
    }
  }, []);

  // ── Text-to-Speech (Spoken Answers with Chunking & Voice Matching) ──

  const speak = useCallback(
    (text: string, langOverride?: SupportedLanguage) => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) {
        setErrorMessage("Text-to-speech is not supported in this browser.");
        return;
      }

      const synth = window.speechSynthesis;
      synth.cancel(); // Stop ongoing speech

      // Clean markdown, links, and code blocks for crisp speech output
      const cleanText = text
        .replace(/```[\s\S]*?```/g, " ")
        .replace(/`.*?`/g, " ")
        .replace(/\[Doc:.*?\]/g, " ")
        .replace(/\[.*?\]\(.*?\)/g, " ")
        .replace(/[#*_\-~>]/g, " ")
        .replace(/\s+/g, " ")
        .trim();

      if (!cleanText) return;

      const targetLang = langOverride || language;
      const targetCode = langCodeMap[targetLang] || "mr-IN";

      // Split into sentences so Chrome never times out on long text
      const sentences = cleanText
        .split(/(?<=[.?!।\n])\s+/)
        .filter((s) => s.trim().length > 0);

      const allVoices = synth.getVoices();
      // Match closest voice
      let selectedVoice = allVoices.find(
        (v) => v.lang === targetCode || v.lang.replace("_", "-") === targetCode
      );

      // Indic fallbacks
      if (!selectedVoice && (targetLang === "mr" || targetLang === "hi")) {
        selectedVoice = allVoices.find(
          (v) => v.lang.startsWith("mr") || v.lang.startsWith("hi") || v.lang === "en-IN"
        );
      }

      utteranceQueueRef.current = [];
      currentUtteranceIndexRef.current = 0;

      sentences.forEach((sentence, idx) => {
        const u = new SpeechSynthesisUtterance(sentence);
        u.lang = targetCode;
        if (selectedVoice) u.voice = selectedVoice;
        u.rate = 0.95;
        u.pitch = 1.0;

        u.onstart = () => {
          if (idx === 0) {
            setIsPlaying(true);
            setIsPaused(false);
          }
        };

        u.onend = () => {
          if (idx === sentences.length - 1) {
            setIsPlaying(false);
            setIsPaused(false);
          }
        };

        u.onerror = (e) => {
          console.warn("Speech synthesis chunk error:", e);
          if (idx === sentences.length - 1) {
            setIsPlaying(false);
            setIsPaused(false);
          }
        };

        utteranceQueueRef.current.push(u);
      });

      // Play sequentially
      utteranceQueueRef.current.forEach((u) => synth.speak(u));
    },
    [language]
  );

  const pauseSpeech = useCallback(() => {
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.pause();
      setIsPaused(true);
    }
  }, []);

  const resumeSpeech = useCallback(() => {
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.resume();
      setIsPaused(false);
    }
  }, []);

  const stopSpeech = useCallback(() => {
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
      setIsPlaying(false);
      setIsPaused(false);
    }
  }, []);

  return {
    isRecording,
    transcript,
    interimTranscript,
    startRecording,
    stopRecording,
    speak,
    pauseSpeech,
    resumeSpeech,
    stopSpeech,
    isPlaying,
    isPaused,
    hasPermission,
    errorMessage,
    supported,
  };
}
