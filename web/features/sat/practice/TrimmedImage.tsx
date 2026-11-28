'use client'

import React, { useEffect, useState } from 'react'

/**
 * A question picture with the blank margin cut off and enlarged to fill its pane, so the text is readable.
 * Falls back to the plain picture wherever a canvas is not available.
 */
/** Every question picture is drawn at this one scale, so a long answer and a short one have the same size of text. */
export const PICTURE_SCALE = 1.35

export function TrimmedImage({ src, alt, scale = PICTURE_SCALE, className = '', onSize }: { src: string; alt: string; scale?: number; className?: string; onSize?: (width: number) => void }) {
  const [cut, setCut] = useState<{ url: string; w: number; h: number } | null>(null)

  useEffect(() => {
    let live = true
    setCut(null)
    const img = new Image()
    img.onload = () => {
      try {
        const w = img.naturalWidth, h = img.naturalHeight
        const probe = document.createElement('canvas')
        probe.width = w
        probe.height = h
        const pg = probe.getContext('2d', { willReadFrequently: true })
        if (!pg || !w || !h) return
        pg.drawImage(img, 0, 0)
        const data = pg.getImageData(0, 0, w, h).data
        let x0 = w, y0 = h, x1 = -1, y1 = -1
        for (let y = 0; y < h; y++)
          for (let x = 0; x < w; x++) {
            const i = (y * w + x) * 4
            if (data[i + 3] > 20 && (data[i] < 200 || data[i + 1] < 200 || data[i + 2] < 200)) {
              if (x < x0) x0 = x
              if (x > x1) x1 = x
              if (y < y0) y0 = y
              if (y > y1) y1 = y
            }
          }
        if (x1 < 0) return
        const pad = 6
        x0 = Math.max(0, x0 - pad); y0 = Math.max(0, y0 - pad); x1 = Math.min(w - 1, x1 + pad); y1 = Math.min(h - 1, y1 + pad)
        const cw = x1 - x0 + 1, ch = y1 - y0 + 1
        const out = document.createElement('canvas')
        out.width = cw
        out.height = ch
        const g = out.getContext('2d')!
        g.fillStyle = '#fff'
        g.fillRect(0, 0, cw, ch)
        g.drawImage(img, x0, y0, cw, ch, 0, 0, cw, ch)
        if (live) {
          setCut({ url: out.toDataURL('image/png'), w: cw, h: ch })
          onSize?.(cw)
        }
      } catch {
        /* keep the plain picture */
      }
    }
    img.src = src
    return () => {
      live = false
    }
  }, [src])

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={cut?.url ?? src}
      alt={alt}
      data-original={src}
      className={`rounded-md bg-white ${className}`}
      style={cut ? { width: `min(100%, ${Math.round(cut.w * scale)}px)`, height: 'auto' } : { maxWidth: '100%' }}
    />
  )
}
