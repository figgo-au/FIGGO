// Where the demo video's captions go, worked out from the picture itself (DemoVideo.tsx).
//
// Why: the browser places a caption as a share of the video *element* (line:88% in the .vtt)
// and sizes its text from the element too. On the page the element is exactly the picture,
// so that works. In fullscreen the element is the whole screen: on a computer the tall
// picture sits in the middle with black bands at the sides, and the browser made the text
// about 1.8 times too big, so captions spilled onto the green bar printed on the video; on a
// phone the picture has black bands above and below, so 88% of the screen is not 88% of the
// picture. Here both are worked out from the picture's own box instead.

export type Box = { width: number; height: number }

// The caption's text height as a share of the picture's height: 14 px on the page's
// 626 px tall video, the size Kalam approved on 13 Nov.
export const TEXT_SHARE = 14 / 626

// The picture inside the element: the whole video, as large as fits, centred (how a <video>
// shows its picture by default, like object-fit: contain).
export function pictureIn(element: Box, video: Box): { top: number; height: number } {
  if (element.height <= 0 || element.width <= 0) return { top: 0, height: 0 }
  const ratio = video.width > 0 && video.height > 0 ? video.width / video.height : 9 / 16
  const height = Math.min(element.height, element.width / ratio)
  return { top: (element.height - height) / 2, height }
}

// For a caption whose top belongs at `share` of the picture's height (0.88 for line:88%):
// the line to give the browser (a percentage of the element) and the text size in pixels.
export function captionPlacement(element: Box, video: Box, share: number): { line: number; textPx: number } {
  const picture = pictureIn(element, video)
  if (picture.height <= 0) return { line: share * 100, textPx: 0 }
  const line = ((picture.top + share * picture.height) / element.height) * 100
  return { line: Math.round(line * 100) / 100, textPx: Math.round(TEXT_SHARE * picture.height * 10) / 10 }
}
