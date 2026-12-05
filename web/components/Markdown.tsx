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

type HastNode = { type: string; tagName?: string; value?: string; properties?: Record<string, unknown>; children?: HastNode[] }

const TRAILING = /^[.,;:?!)]+/

function isInlineMath(node: HastNode): boolean {
  if (node.type !== 'element') return false
  if (node.tagName === 'img') return String(node.properties?.src ?? '').startsWith('/api/bank/image/')
  const cls = node.properties?.className
  return node.tagName === 'span' && Array.isArray(cls) && cls.includes('katex')
}

/** An equation (picture or KaTeX) and the punctuation right after it ("k?") are kept on one line, with no gap between them,
 *  so a lone "?" never wraps onto a line of its own after a tall equation. */
export function rehypeGlueEquations() {
  const glue = (node: HastNode) => {
    const kids = node.children
    if (!kids) return
    for (let i = 0; i < kids.length; i++) {
      const kid = kids[i]
      glue(kid)
      const next = kids[i + 1]
      const mark = next?.type === 'text' ? TRAILING.exec(next.value ?? '') : null
      if (!mark || !isInlineMath(kid)) continue
      if (kid.tagName === 'img') kid.properties = { ...kid.properties, dataGlued: 'true' }
      kids[i] = { type: 'element', tagName: 'span', properties: { className: ['whitespace-nowrap'] }, children: [kid, { type: 'text', value: mark[0] }] }
      next.value = (next.value ?? '').slice(mark[0].length)
      if (!next.value) kids.splice(i + 1, 1)
    }
  }
  return (tree: HastNode) => glue(tree)
}

/** Text with $math$ and basic markdown. Raw HTML in the text is never rendered, except that <u>...</u> is drawn as an underline. */
export function Markdown({ text, className }: { text: string; className?: string }) {
  return (
    <div className={`md-content ${className ?? ''}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex, rehypeGlueEquations]}
        components={{
          img: ({ src, alt, node }) => {
            // An equation cut out of a question: sized and raised so it sits in the sentence like part of the text, in any theme.
            const source = typeof src === 'string' ? src : ''
            if (!source.startsWith('/api/bank/image/')) return null
            const query = new URLSearchParams(source.split('?')[1] ?? '')
            const height = Number(query.get('h'))
            const lift = Number(query.get('v'))
            const sized = Number.isFinite(height) && height > 0 && height < 12
            // no margin before the punctuation glued to it
            const glued = node?.properties?.dataGlued === 'true'
            return (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={source}
                alt={alt || 'equation'}
                data-testid="equation"
                className="inline-block max-w-none dark:invert"
                style={sized ? { height: `${height * EQ_FIT}em`, verticalAlign: `${(Number.isFinite(lift) ? lift : 0) * EQ_FIT}em`, margin: glued ? '0 0 0 0.1em' : '0 0.1em' } : undefined}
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
