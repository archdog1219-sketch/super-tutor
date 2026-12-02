'use client'

import React from 'react'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import 'katex/dist/katex.min.css'

const UNDERLINE = '#sat-underline'

/** Questions underline a word, claim or sentence ("the underlined sentence"). Stored as <u>...</u>, drawn here without allowing any other HTML. */
// the printed equations are measured against the printed page; this brings them down to the size of the words on screen
const EQ_FIT = 0.68

export function withUnderlines(text: string): string {
  return text.replace(/<u>([\s\S]*?)<\/u>/g, (_m, inner: string) => `[${inner.replace(/\n+/g, ' ')}](${UNDERLINE})`)
}

/** Text with $math$ and basic markdown. Raw HTML in the text is never rendered, except that <u>...</u> is drawn as an underline. */
export function Markdown({ text, className }: { text: string; className?: string }) {
  return (
    <div className={`md-content ${className ?? ''}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          img: ({ src, alt }) => {
            // An equation cut out of a question: sized and raised so it sits in the sentence like part of the text, in any theme.
            const source = typeof src === 'string' ? src : ''
            if (!source.startsWith('/api/bank/image/')) return null
            const query = new URLSearchParams(source.split('?')[1] ?? '')
            const height = Number(query.get('h'))
            const lift = Number(query.get('v'))
            const sized = Number.isFinite(height) && height > 0 && height < 12
            return (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={source}
                alt={alt || 'equation'}
                data-testid="equation"
                className="inline-block max-w-none dark:invert"
                style={sized ? { height: `${height * EQ_FIT}em`, verticalAlign: `${(Number.isFinite(lift) ? lift : 0) * EQ_FIT}em`, margin: '0 0.1em' } : undefined}
              />
            )
          },
          a: ({ href, children, ...rest }) =>
            href === UNDERLINE ? (
              <u data-testid="underlined" className="underline decoration-2 underline-offset-4">
                {children}
              </u>
            ) : (
              <a href={href} {...rest}>
                {children}
              </a>
            ),
        }}
      >
        {withUnderlines(text)}
      </ReactMarkdown>
    </div>
  )
}
