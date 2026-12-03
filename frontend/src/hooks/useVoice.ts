"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { SupportedLanguage } from "@/lib/constants";

export interface VoiceAvailabilityInfo {
  availability: "exact" | "fallback" | "none" | "loading";
  voiceName: string | null;
  voiceLang: string | null;
  notice: string | null;
}

export interface SpeechProgress {
  current: number;
  total: number;
}

const LANG_CODE_MAP: Record<SupportedLanguage, string> = {
  mr: "mr-IN",
  hi: "hi-IN",
  en: "en-IN",
};

/**
 * Strip Markdown syntax, citations, URLs, and UI symbols while preserving
 * natural pauses at headings, paragraph breaks, and list items.
 */
export function prepareTextForSpeech(rawText: string, lang: SupportedLanguage): string {
  if (!rawText) return "";

  const pauseChar = lang === "en" ? "." : "।";

  // Remove RELATED_QUESTIONS trailing block if accidentally passed
  let text = rawText.split("RELATED_QUESTIONS:")[0];

  // Remove code blocks and inline code
  text = text.replace(/```[\s\S]*?```/g, " ");
  text = text.replace(/`([^`]*)`/g, "$1");

  // Remove inline [Doc: ..., Page: ...] citations
  text = text.replace(/\[Doc:\s*[^\]]+\]/gi, "");

  // Convert Markdown links [label](url) -> label
  text = text.replace(/\[([^\]]+)\]\([^\)]+\)/g, "$1");

  // Remove bare URLs
  text = text.replace(/https?:\/\/\S+/g, "");

  // Remove Markdown table divider rows like |---|---|
  text = text.replace(/^\s*\|?[\s:-]+\|[\s|:-]*$/gm, "");

  // Replace table pipes with commas for natural reading
  text = text.replace(/\|/g, ", ");

  // Remove common UI emojis/symbols
  text = text.replace(/[✅⚠️🚩🇮🇳🌐📄🔊▶⏸⏹]/g, " ");

  const lines = text.split(/\r?\n/);
  const processedLines: string[] = [];

  for (let line of lines) {
    // Strip heading markers (#), blockquotes (>), and bullet prefixes (-, *, •)
    line = line
      .replace(/^\s*#{1,6}\s*/, "")
      .replace(/^\s*>\s*/, "")
      .replace(/^\s*[-*•]\s+/, "")
      .replace(/[*_~]+/g, "")
      .replace(/\s+/g, " ")
      .trim();

    if (!line) continue;

    // Ensure headings and list items end with sentence punctuation so TTS pauses naturally
    if (!/[।॥.?!:;]$/.test(line)) {
      line = `${line}${pauseChar}`;
    }
    processedLines.push(line);
  }

  return processedLines.join(" ").replace(/\s+/g, " ").trim();
}

/**
 * Split cleaned speech text into safe chunks (<= maxLen chars) so browsers never
 * hit the Chromium ~15-second synthesis cutoff or drop long responses.
 */
export function splitIntoSpeechChunks(cleanText: string, maxLen: number = 175): string[] {
  if (!cleanText) return [];

  // Protect abbreviations and decimal/comma numbers before splitting
  const abbrevs = ["क्र.", "दि.", "रु.", "रू.", "ता.", "जि.", "अ.क्र.", "प्र.क्र.", "Rs.", "No.", "Dr.", "Mr.", "Mrs."];
  let work = cleanText;
  const holders: Record<string, string> = {};
  abbrevs.forEach((ab, i) => {
    const tok = `__ABBR_${i}__`;
    holders[tok] = ab;
    work = work.split(ab).join(tok);
  });

  // Split at sentence terminators followed by whitespace
  const rawSentences = work
    .split(/(?<=[।॥?!])\s+|(?<=[A-Za-z0-9\u0900-\u097F\)])\.\s+/)
    .map((s) => {
      let restored = s;
      Object.entries(holders).forEach(([tok, ab]) => {
        restored = restored.split(tok).join(ab);
      });
      return restored.trim();
    })
    .filter((s) => s.length > 0);

  const chunks: string[] = [];
  for (const sentence of rawSentences) {
    if (sentence.length <= maxLen) {
      chunks.push(sentence);
      continue;
    }

    // Split overly long sentences on commas/semicolons first, then words
    const subParts = sentence.split(/(?<=[,;:])\s+/);
    let buf = "";
    for (const part of subParts) {
      if (part.length > maxLen) {
        if (buf) {
          chunks.push(buf.trim());
          buf = "";
        }
        const words = part.split(/\s+/);
        let wordBuf = "";
        for (const w of words) {
          if (wordBuf.length + w.length + 1 > maxLen && wordBuf) {
            chunks.push(wordBuf.trim());
            wordBuf = w;
          } else {
            wordBuf = wordBuf ? `${wordBuf} ${w}` : w;
          }
        }
        if (wordBuf) chunks.push(wordBuf.trim());
      } else if (buf.length + part.length + 1 > maxLen && buf) {
        chunks.push(buf.trim());
        buf = part;
      } else {
        buf = buf ? `${buf} ${part}` : part;
      }
    }
    if (buf.trim()) chunks.push(buf.trim());
  }

  return chunks;
}

function selectBestVoice(
  allVoices: SpeechSynthesisVoice[],
  targetLang: SupportedLanguage
): { voice: SpeechSynthesisVoice | null; availability: "exact" | "fallback" | "none" } {
  if (!allVoices || allVoices.length === 0) {
    return { voice: null, availability: "none" };
  }

  const norm = (l: string) => (l || "").replace("_", "-").toLowerCase();
  const targetCode = LANG_CODE_MAP[targetLang].toLowerCase();

  // 1. Exact locale match (e.g. mr-in, hi-in, en-in)
  const exactLocale = allVoices.find((v) => norm(v.lang) === targetCode);
  if (exactLocale) return { voice: exactLocale, availability: "exact" };

  // 2. Same language prefix (e.g. mr, hi, en-us, en-gb)
  const langPrefix = allVoices.find((v) => norm(v.lang).startsWith(`${targetLang}-`) || norm(v.lang) === targetLang);
  if (langPrefix) return { voice: langPrefix, availability: "exact" };

  // 3. Name match fallback (some browsers tag voices by name)
  const nameHints: Record<SupportedLanguage, string[]> = {
    mr: ["marathi", "मराठी"],
    hi: ["hindi", "हिन्दी"],
    en: ["english", "india"],
  };
  const byName = allVoices.find((v) =>
    nameHints[targetLang].some((h) => (v.name || "").toLowerCase().includes(h))
  );
  if (byName) return { voice: byName, availability: "exact" };

  // 4. Cross-Indic Devanagari fallback for Marathi <-> Hindi
  if (targetLang === "mr") {
    const hiFallback = allVoices.find((v) => norm(v.lang).startsWith("hi"));
    if (hiFallback) return { voice: hiFallback, availability: "fallback" };
  }
  if (targetLang === "hi") {
    const mrFallback = allVoices.find((v) => norm(v.lang).startsWith("mr"));
    if (mrFallback) return { voice: mrFallback, availability: "fallback" };
  }

  // 5. Indian English or default browser voice fallback
  const enIn = allVoices.find((v) => norm(v.lang) === "en-in");
  if (enIn) return { voice: enIn, availability: "fallback" };

  const anyDefault = allVoices.find((v) => v.default) || allVoices[0];
  return { voice: anyDefault, availability: "fallback" };
}

export function useVoice(language: SupportedLanguage = "mr") {
  const [isRecording, setIsRecording] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [interimTranscript, setInterimTranscript] = useState("");
  const [isPlaying, setIsPlaying] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [playbackRate, setPlaybackRateState] = useState<number>(1.0);
  const [progress, setProgress] = useState<SpeechProgress>({ current: 0, total: 0 });
  const [hasPermission, setHasPermission] = useState<boolean | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [supported, setSupported] = useState(true);
  const [ttsSupported, setTtsSupported] = useState(true);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [voiceStatus, setVoiceStatus] = useState<VoiceAvailabilityInfo>({
    availability: "loading",
    voiceName: null,
    voiceLang: null,
    notice: null,
  });

  const recognitionRef = useRef<any>(null);
  const synthRef = useRef<SpeechSynthesis | null>(null);
  const chunksRef = useRef<string[]>([]);
  const chunkIndexRef = useRef<number>(0);
  const sessionIdRef = useRef<number>(0);
  const activeLangRef = useRef<SupportedLanguage>(language);
  const rateRef = useRef<number>(1.0);
  const lastSpokenTextRef = useRef<string>("");
  const lastSpokenLangRef = useRef<SupportedLanguage>(language);
  const currentUtteranceRef = useRef<SpeechSynthesisUtterance | null>(null);

  const computeVoiceStatus = useCallback(
    (voiceList: SpeechSynthesisVoice[], targetLang: SupportedLanguage): VoiceAvailabilityInfo => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) {
        return {
          availability: "none",
          voiceName: null,
          voiceLang: null,
          notice: "Text-to-speech is not supported in this browser.",
        };
      }
      if (!voiceList || voiceList.length === 0) {
        return {
          availability: "none",
          voiceName: null,
          voiceLang: null,
          notice:
            targetLang === "mr"
              ? "No system speech voices detected in this browser. Marathi voice output may be unavailable offline."
              : "No speech synthesis voices are currently installed in this browser.",
        };
      }

      const { voice, availability } = selectBestVoice(voiceList, targetLang);
      if (!voice || availability === "none") {
        return {
          availability: "none",
          voiceName: null,
          voiceLang: null,
          notice: `No voice available for ${LANG_CODE_MAP[targetLang]}.`,
        };
      }

      if (availability === "fallback") {
        const langLabel =
          targetLang === "mr"
            ? "Marathi (mr-IN)"
            : targetLang === "hi"
            ? "Hindi (hi-IN)"
            : "English (en-IN)";
        return {
          availability: "fallback",
          voiceName: voice.name,
          voiceLang: voice.lang,
          notice: `Native ${langLabel} voice is not installed in this browser. Using fallback voice: ${voice.name} (${voice.lang}).`,
        };
      }

      return {
        availability: "exact",
        voiceName: voice.name,
        voiceLang: voice.lang,
        notice: null,
      };
    },
    []
  );

  // Initialize SpeechRecognition and SpeechSynthesis voices
  useEffect(() => {
    if (typeof window !== "undefined") {
      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

      if (!SpeechRecognition) {
        setSupported(false);
      }

      if ("speechSynthesis" in window) {
        const synth = window.speechSynthesis;
        synthRef.current = synth;

        const updateVoices = () => {
          const loaded = synth.getVoices();
          if (loaded && loaded.length > 0) {
            setVoices(loaded);
            setVoiceStatus(computeVoiceStatus(loaded, activeLangRef.current));
          } else {
            setVoiceStatus(computeVoiceStatus([], activeLangRef.current));
          }
        };

        updateVoices();
        synth.addEventListener?.("voiceschanged", updateVoices);

        return () => {
          synth.removeEventListener?.("voiceschanged", updateVoices);
          if (recognitionRef.current) {
            try {
              recognitionRef.current.abort();
            } catch {}
          }
          sessionIdRef.current += 1;
          synth.cancel();
        };
      } else {
        setTtsSupported(false);
        setVoiceStatus({
          availability: "none",
          voiceName: null,
          voiceLang: null,
          notice: "Text-to-speech is not supported in this browser.",
        });
      }
    }
  }, [computeVoiceStatus]);

  // Cancel active speech cleanly and recompute voice availability when language switches
  useEffect(() => {
    const prevLang = activeLangRef.current;
    activeLangRef.current = language;
    if (prevLang !== language && synthRef.current) {
      sessionIdRef.current += 1;
      synthRef.current.cancel();
      setIsPlaying(false);
      setIsPaused(false);
      setProgress({ current: 0, total: 0 });
    }
    const currentVoices = synthRef.current ? synthRef.current.getVoices() : voices;
    setVoiceStatus(computeVoiceStatus(currentVoices, language));
  }, [language, voices, computeVoiceStatus]);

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
        recognition.lang = LANG_CODE_MAP[language] || "mr-IN";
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
          if (onInterimOrFinal) onInterimOrFinal(combined);
        };

        recognition.onerror = (event: any) => {
          const err = event.error;
          if (err === "no-speech") return;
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

        recognition.onend = () => setIsRecording(false);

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

  // ── Text-to-Speech (Sequential Chunk Queue + Full Controls) ────────

  const speakChunkAt = useCallback(
    (index: number, sessionId: number, targetLang: SupportedLanguage) => {
      const synth = synthRef.current || (typeof window !== "undefined" ? window.speechSynthesis : null);
      if (!synth || sessionId !== sessionIdRef.current) return;

      const chunks = chunksRef.current;
      if (index >= chunks.length) {
        setIsPlaying(false);
        setIsPaused(false);
        setProgress({ current: chunks.length, total: chunks.length });
        currentUtteranceRef.current = null;
        return;
      }

      chunkIndexRef.current = index;
      setProgress({ current: index + 1, total: chunks.length });

      const allVoices = synth.getVoices();
      const { voice } = selectBestVoice(allVoices, targetLang);

      const utterance = new SpeechSynthesisUtterance(chunks[index]);
      utterance.lang = voice?.lang || LANG_CODE_MAP[targetLang] || "mr-IN";
      if (voice) utterance.voice = voice;
      utterance.rate = rateRef.current;
      utterance.pitch = 1.0;

      utterance.onstart = () => {
        if (sessionId !== sessionIdRef.current) return;
        setIsPlaying(true);
        setIsPaused(false);
      };

      utterance.onend = () => {
        if (sessionId !== sessionIdRef.current) return;
        speakChunkAt(index + 1, sessionId, targetLang);
      };

      utterance.onerror = (e: SpeechSynthesisErrorEvent) => {
        if (sessionId !== sessionIdRef.current) return;
        // 'interrupted' / 'canceled' happen during user stop/pause/rate change
        if (e.error === "interrupted" || e.error === "canceled") return;
        console.warn("Speech synthesis chunk error:", e.error);
        // Continue to next chunk if a single chunk failed, unless synthesis failed globally
        if (e.error === "synthesis-unavailable" || e.error === "language-unavailable") {
          setErrorMessage(`Speech synthesis error (${e.error}) for ${LANG_CODE_MAP[targetLang]}.`);
          setIsPlaying(false);
          setIsPaused(false);
          return;
        }
        speakChunkAt(index + 1, sessionId, targetLang);
      };

      currentUtteranceRef.current = utterance;
      synth.speak(utterance);
    },
    []
  );

  const speak = useCallback(
    (text: string, langOverride?: SupportedLanguage) => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) {
        setErrorMessage("Text-to-speech is not supported in this browser.");
        return;
      }

      const synth = window.speechSynthesis;
      synthRef.current = synth;
      setErrorMessage(null);

      // Cancel previous playback cleanly
      sessionIdRef.current += 1;
      const mySession = sessionIdRef.current;
      synth.cancel();

      const targetLang = langOverride || activeLangRef.current;
      lastSpokenTextRef.current = text;
      lastSpokenLangRef.current = targetLang;

      const cleanText = prepareTextForSpeech(text, targetLang);
      if (!cleanText) {
        setIsPlaying(false);
        setIsPaused(false);
        return;
      }

      const chunks = splitIntoSpeechChunks(cleanText, 175);
      if (chunks.length === 0) {
        setIsPlaying(false);
        setIsPaused(false);
        return;
      }

      chunksRef.current = chunks;
      chunkIndexRef.current = 0;
      setProgress({ current: 1, total: chunks.length });
      setIsPlaying(true);
      setIsPaused(false);

      const startPlayback = () => {
        if (mySession !== sessionIdRef.current) return;
        const loadedVoices = synth.getVoices();
        setVoiceStatus(computeVoiceStatus(loadedVoices, targetLang));
        speakChunkAt(0, mySession, targetLang);
      };

      // Handle async voice loading in Chrome/Edge if getVoices() is initially empty
      if (synth.getVoices().length === 0) {
        let started = false;
        const onVoices = () => {
          if (started) return;
          started = true;
          synth.removeEventListener?.("voiceschanged", onVoices);
          startPlayback();
        };
        synth.addEventListener?.("voiceschanged", onVoices);
        setTimeout(() => {
          if (!started) {
            started = true;
            synth.removeEventListener?.("voiceschanged", onVoices);
            startPlayback();
          }
        }, 300);
      } else {
        // Brief micro-delay after synth.cancel() prevents Chromium from swallowing first utterance
        setTimeout(startPlayback, 30);
      }
    },
    [computeVoiceStatus, speakChunkAt]
  );

  const pauseSpeech = useCallback(() => {
    const synth = synthRef.current || (typeof window !== "undefined" ? window.speechSynthesis : null);
    if (synth && isPlaying) {
      synth.pause();
      setIsPaused(true);
    }
  }, [isPlaying]);

  const resumeSpeech = useCallback(() => {
    const synth = synthRef.current || (typeof window !== "undefined" ? window.speechSynthesis : null);
    if (!synth) return;
    if (synth.paused) {
      synth.resume();
      setIsPaused(false);
    } else if (isPaused && chunksRef.current.length > 0) {
      // Fallback if browser dropped paused queue: resume cleanly from current chunk
      const resumeSession = ++sessionIdRef.current;
      synth.cancel();
      setIsPaused(false);
      setIsPlaying(true);
      setTimeout(() => {
        speakChunkAt(chunkIndexRef.current, resumeSession, lastSpokenLangRef.current);
      }, 30);
    }
  }, [isPaused, speakChunkAt]);

  const stopSpeech = useCallback(() => {
    sessionIdRef.current += 1;
    const synth = synthRef.current || (typeof window !== "undefined" ? window.speechSynthesis : null);
    if (synth) {
      synth.cancel();
    }
    currentUtteranceRef.current = null;
    chunksRef.current = [];
    chunkIndexRef.current = 0;
    setIsPlaying(false);
    setIsPaused(false);
    setProgress({ current: 0, total: 0 });
  }, []);

  const replaySpeech = useCallback(() => {
    if (lastSpokenTextRef.current) {
      speak(lastSpokenTextRef.current, lastSpokenLangRef.current);
    }
  }, [speak]);

  const setPlaybackRate = useCallback(
    (newRate: number) => {
      const clamped = Math.min(2.0, Math.max(0.5, newRate));
      rateRef.current = clamped;
      setPlaybackRateState(clamped);

      // If currently playing, apply new rate immediately from current chunk
      if (isPlaying && !isPaused && chunksRef.current.length > 0) {
        const synth = synthRef.current || (typeof window !== "undefined" ? window.speechSynthesis : null);
        if (synth) {
          const mySession = ++sessionIdRef.current;
          synth.cancel();
          setTimeout(() => {
            speakChunkAt(chunkIndexRef.current, mySession, lastSpokenLangRef.current);
          }, 30);
        }
      }
    },
    [isPlaying, isPaused, speakChunkAt]
  );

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
    replaySpeech,
    playbackRate,
    setPlaybackRate,
    progress,
    isPlaying,
    isPaused,
    hasPermission,
    errorMessage,
    supported,
    ttsSupported,
    voiceStatus,
  };
}
