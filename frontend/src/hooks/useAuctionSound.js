import { useEffect, useRef, useState } from "react";

const SOUND_KEY = "word-auction:group-sound";

function readSoundPreference() {
  try {
    return localStorage.getItem(SOUND_KEY) !== "off";
  } catch {
    return true;
  }
}

function unlockAudio(audio) {
  try {
    audio.current ??= new window.AudioContext();
    if (audio.current.state === "suspended") void audio.current.resume().catch(() => {});
  } catch {
    // Звук может быть недоступен в браузере.
  }
}

function playTone(context) {
  if (context?.state !== "running" || document.hidden) return;
  const tone = context.createOscillator();
  const volume = context.createGain();
  const now = context.currentTime;
  tone.frequency.value = 660;
  volume.gain.setValueAtTime(0.04, now);
  volume.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
  tone.connect(volume).connect(context.destination);
  tone.onended = () => { tone.disconnect(); volume.disconnect(); };
  tone.start(now);
  tone.stop(now + 0.16);
}

export default function useAuctionSound(roundNumber, lotId) {
  const [enabled, setEnabled] = useState(readSoundPreference);
  const audio = useRef(null);
  const previous = useRef(null);
  const supported = typeof window.AudioContext === "function";

  useEffect(() => {
    if (!supported || !enabled) return;
    const unlock = () => unlockAudio(audio);
    if (navigator.userActivation?.hasBeenActive) unlock();
    document.addEventListener("pointerdown", unlock);
    document.addEventListener("keydown", unlock);
    return () => {
      document.removeEventListener("pointerdown", unlock);
      document.removeEventListener("keydown", unlock);
    };
  }, [enabled, supported]);

  useEffect(() => {
    const last = previous.current;
    previous.current = lotId ? { roundNumber, lotId } : null;
    if (enabled && lotId && last && last.roundNumber === roundNumber && last.lotId !== lotId) {
      playTone(audio.current);
    }
  }, [enabled, lotId, roundNumber]);

  useEffect(() => () => {
    if (audio.current) {
      void audio.current.close().catch(() => {});
      audio.current = null;
    }
  }, []);

  function toggle() {
    const next = !enabled;
    if (next && supported) unlockAudio(audio);
    setEnabled(next);
    try {
      localStorage.setItem(SOUND_KEY, next ? "on" : "off");
    } catch {
      // Настройка действует до закрытия страницы.
    }
  }

  return { enabled, supported, toggle };
}
