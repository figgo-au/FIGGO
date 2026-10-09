// The browser's own speech: recognition (Chrome, Edge, Safari) and speaking aloud (all
// modern browsers). Used for the test call, so an owner can talk to their AI front desk
// without a phone line. Feature-detected: where it isn't available the page says so and
// typing still works.

interface RecognitionResult { 0: { transcript: string }; isFinal: boolean }
interface RecognitionEvent { results: ArrayLike<RecognitionResult> }
interface Recognition {
  lang: string; interimResults: boolean; continuous: boolean; maxAlternatives: number
  onresult: ((e: RecognitionEvent) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
  start(): void; stop(): void; abort(): void
}
type RecognitionCtor = new () => Recognition

function ctor(): RecognitionCtor | null {
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export const canListen = () => typeof window !== 'undefined' && ctor() !== null
export const canSpeak = () => typeof window !== 'undefined' && 'speechSynthesis' in window

/** Listen once: resolves with what was said (or '' for nothing), rejects on a mic problem. */
export function listenOnce(lang: string, onInterim?: (text: string) => void): { done: Promise<string>; stop: () => void } {
  const Ctor = ctor()
  if (!Ctor) return { done: Promise.reject(new Error('This browser can’t listen. Try Chrome or Edge, or type instead.')), stop: () => {} }
  const r = new Ctor()
  r.lang = lang; r.interimResults = true; r.continuous = false; r.maxAlternatives = 1
  let finalText = ''
  const done = new Promise<string>((resolve, reject) => {
    r.onresult = e => {
      let interim = ''
      for (let i = 0; i < e.results.length; i++) {
        const res = e.results[i]
        if (res.isFinal) finalText += res[0].transcript
        else interim += res[0].transcript
      }
      onInterim?.(finalText + interim)
    }
    r.onerror = e => {
      if (e.error === 'no-speech' || e.error === 'aborted') resolve('')
      else reject(new Error(e.error === 'not-allowed' ? 'Microphone access was blocked. Allow it in the address bar, or type instead.' : `Couldn’t hear you (${e.error}).`))
    }
    r.onend = () => resolve(finalText.trim())
  })
  r.start()
  return { done, stop: () => r.stop() }
}

/** Say `text` in `lang` with the closest voice the device has. Resolves when finished. */
export function speak(text: string, lang: string): Promise<void> {
  if (!canSpeak() || !text) return Promise.resolve()
  return new Promise(resolve => {
    const u = new SpeechSynthesisUtterance(text)
    u.lang = lang
    const voices = window.speechSynthesis.getVoices()
    const voice = voices.find(v => v.lang === lang) ?? voices.find(v => v.lang.startsWith(lang.split('-')[0]))
    if (voice) u.voice = voice
    u.rate = 1.02
    // Some browsers never fire onend (no voices installed, a backgrounded tab): never let
    // that freeze the call -- give up after roughly how long the sentence would take.
    const fallback = setTimeout(resolve, Math.min(20000, 1500 + text.split(/\s+/).length * 450))
    u.onend = () => { clearTimeout(fallback); resolve() }
    u.onerror = () => { clearTimeout(fallback); resolve() }
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(u)
  })
}

export function stopSpeaking() {
  if (canSpeak()) window.speechSynthesis.cancel()
}
