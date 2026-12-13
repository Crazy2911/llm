"use client";

/**
 * Global Audio & Speech Manager (Task 3 - #3):
 * Prevents overlapping voices and immediately cuts all TTS / HTML5 Audio / in-flight
 * voice requests whenever a new button is pressed or the user navigates away (Back/popstate/unmount).
 */

const activeAudios = new Set<HTMLAudioElement>();
const activeControllers = new Set<AbortController>();

export function registerVoiceAbortController(): AbortController {
  const ctrl = new AbortController();
  activeControllers.add(ctrl);
  return ctrl;
}

export function releaseVoiceAbortController(ctrl: AbortController): void {
  activeControllers.delete(ctrl);
}

export function stopAllVoice(): void {
  // 1. Cancel browser SpeechSynthesis immediately
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // ignore
    }
  }

  // 2. Pause and reset every active HTMLAudioElement
  activeAudios.forEach((audio) => {
    try {
      audio.pause();
      audio.currentTime = 0;
      audio.src = "";
    } catch {
      // ignore
    }
  });
  activeAudios.clear();

  // 3. Abort all in-flight voice/TTS fetches
  activeControllers.forEach((ctrl) => {
    try {
      ctrl.abort();
    } catch {
      // ignore
    }
  });
  activeControllers.clear();
}

export function playManagedAudio(
  url: string,
  fallbackText?: string,
  lang: string = "en-IN",
  onEnd?: () => void
): HTMLAudioElement | null {
  stopAllVoice();
  if (typeof window === "undefined") return null;
  try {
    const audio = new Audio(url);
    activeAudios.add(audio);
    audio.onended = () => {
      activeAudios.delete(audio);
      onEnd?.();
    };
    audio.onerror = () => {
      activeAudios.delete(audio);
      if (fallbackText) {
        speakBrowserText(fallbackText, lang, onEnd);
      } else {
        onEnd?.();
      }
    };
    audio.play().catch(() => {
      activeAudios.delete(audio);
      if (fallbackText) {
        speakBrowserText(fallbackText, lang, onEnd);
      } else {
        onEnd?.();
      }
    });
    return audio;
  } catch {
    if (fallbackText) {
      speakBrowserText(fallbackText, lang, onEnd);
    }
    return null;
  }
}

export function speakBrowserText(text: string, lang: string = "en-IN", onEnd?: () => void) {
  stopAllVoice();
  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    onEnd?.();
    return;
  }
  try {
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = lang;
    utter.rate = 0.94;
    utter.pitch = 1.02;
    const voices = window.speechSynthesis.getVoices();
    const match =
      voices.find((v) => v.lang.toLowerCase() === lang.toLowerCase()) ||
      voices.find((v) => v.lang.toLowerCase().startsWith(lang.slice(0, 2).toLowerCase()));
    if (match) utter.voice = match;
    if (onEnd) utter.onend = onEnd;
    window.speechSynthesis.speak(utter);
  } catch {
    onEnd?.();
  }
}

export function stopBrowserSpeech() {
  stopAllVoice();
}

/**
 * Attach popstate + beforeunload + pagehide listeners so browser Back button
 * or route changes silence all voice audio instantaneously.
 */
export function attachGlobalVoiceNavGuards(): () => void {
  if (typeof window === "undefined") return () => {};
  const onNav = () => stopAllVoice();
  window.addEventListener("popstate", onNav);
  window.addEventListener("beforeunload", onNav);
  window.addEventListener("pagehide", onNav);
  return () => {
    window.removeEventListener("popstate", onNav);
    window.removeEventListener("beforeunload", onNav);
    window.removeEventListener("pagehide", onNav);
    stopAllVoice();
  };
}
