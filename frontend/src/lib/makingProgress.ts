// The progress shown while a picture or reel is being made. Neither tool reports progress,
// so it's an estimate from how long it has been making against how long it usually takes
// (the backend's expected_seconds): steady to 85% by the usual time, then creeping towards
// 95%, never 100% until the file is in.

export function percentDone(elapsed: number, expected: number): number {
  if (elapsed <= 0 || expected <= 0) return 0
  if (elapsed <= expected) return Math.round((85 * elapsed) / expected)
  return Math.min(95, Math.round(85 + 10 * (1 - Math.exp(-(elapsed - expected) / expected))))
}

// Well past the usual time (twice it): the page says so. The server gives up much later
// (making.py give_up_after) and gives the credits back.
export function runningLate(elapsed: number, expected: number): boolean {
  return expected > 0 && elapsed > 2 * expected
}

const PICTURE_STEPS = ['Studying your product photo', 'Setting the scene', 'Getting the light right', 'Adding the finishing touches', 'Almost there']
const REEL_STEPS = ['Studying your product photos', 'Planning the camera move', 'Rendering the frames', 'Smoothing the motion', 'Adding the sound', 'Almost there']

// What it's doing, in words, by how far along it is.
export function stepWords(kind: 'image' | 'video', percent: number): string {
  const steps = kind === 'video' ? REEL_STEPS : PICTURE_STEPS
  const at = Math.min(steps.length - 1, Math.floor((percent / 95) * steps.length))
  return steps[at]
}
