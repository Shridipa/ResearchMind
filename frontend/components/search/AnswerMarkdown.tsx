'use client'

import type { ReactNode } from 'react'

function inline(text: string, keyPrefix: string): ReactNode[] {
  const tokenPattern = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[S\d+\])/g
  return text.split(tokenPattern).filter(Boolean).map((part, index) => {
    const key = `${keyPrefix}-${index}`
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={key} className="font-semibold text-white">{part.slice(2, -2)}</strong>
    if (/^\*[^*]+\*$/.test(part)) return <em key={key}>{part.slice(1, -1)}</em>
    if (/^`[^`]+`$/.test(part)) return <code key={key} className="rounded bg-white/10 px-1.5 py-0.5 text-emerald-100">{part.slice(1, -1)}</code>
    if (/^\[S\d+\]$/.test(part)) return <span key={key} className="mx-0.5 inline-flex rounded border border-emerald-300/20 bg-emerald-300/10 px-1.5 py-0.5 align-middle text-[10px] font-semibold text-emerald-200">{part}</span>
    return part
  })
}

function cells(line: string): string[] {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim())
}

export default function AnswerMarkdown({ content }: { content: string }) {
  const lines = content.replace(/\r\n/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let index = 0

  while (index < lines.length) {
    const line = lines[index].trim()
    if (!line) { index += 1; continue }

    if (/^\|.*\|$/.test(line) && index + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1])) {
      const headers = cells(line)
      index += 2
      const rows: string[][] = []
      while (index < lines.length && /^\s*\|.*\|\s*$/.test(lines[index])) {
        rows.push(cells(lines[index]))
        index += 1
      }
      blocks.push(
        <div key={`table-${blocks.length}`} className="overflow-x-auto rounded-xl border border-white/10">
          <table className="w-full min-w-[480px] border-collapse text-left text-xs">
            <thead className="bg-white/[0.06] text-white/90"><tr>{headers.map((cell, i) => <th key={i} className="px-3 py-2.5 font-semibold">{inline(cell, `th-${i}`)}</th>)}</tr></thead>
            <tbody>{rows.map((row, ri) => <tr key={ri} className="border-t border-white/8 align-top">{headers.map((_, ci) => <td key={ci} className="px-3 py-2.5 leading-6 text-white/70">{inline(row[ci] ?? '', `td-${ri}-${ci}`)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      )
      continue
    }

    const heading = line.match(/^(#{1,3})\s+(.+)$/)
    if (heading) {
      const level = heading[1].length
      const className = level === 1 ? 'text-lg font-semibold text-white' : level === 2 ? 'text-base font-semibold text-white' : 'text-sm font-semibold text-emerald-100'
      blocks.push(<h3 key={`heading-${blocks.length}`} className={className}>{inline(heading[2], `heading-${blocks.length}`)}</h3>)
      index += 1
      continue
    }

    if (/^(---|\*\*\*|___)$/.test(line)) {
      blocks.push(<hr key={`rule-${blocks.length}`} className="border-white/10" />)
      index += 1
      continue
    }

    if (/^\s*[-*+]\s+/.test(line)) {
      const items: string[] = []
      while (index < lines.length && /^\s*[-*+]\s+/.test(lines[index].trim())) {
        items.push(lines[index].trim().replace(/^[-*+]\s+/, ''))
        index += 1
      }
      blocks.push(<ul key={`list-${blocks.length}`} className="list-disc space-y-1.5 pl-5 text-sm leading-7 text-white/80">{items.map((item, i) => <li key={i}>{inline(item, `li-${i}`)}</li>)}</ul>)
      continue
    }

    if (/^\d+[.)]\s+/.test(line)) {
      const items: string[] = []
      while (index < lines.length && /^\d+[.)]\s+/.test(lines[index].trim())) {
        items.push(lines[index].trim().replace(/^\d+[.)]\s+/, ''))
        index += 1
      }
      blocks.push(<ol key={`ordered-${blocks.length}`} className="list-decimal space-y-1.5 pl-5 text-sm leading-7 text-white/80">{items.map((item, i) => <li key={i}>{inline(item, `oli-${i}`)}</li>)}</ol>)
      continue
    }

    if (line.startsWith('>')) {
      blocks.push(<blockquote key={`quote-${blocks.length}`} className="border-l-2 border-emerald-300/40 pl-4 text-sm italic leading-7 text-white/65">{inline(line.replace(/^>\s?/, ''), `quote-${blocks.length}`)}</blockquote>)
      index += 1
      continue
    }

    const paragraph = [line]
    index += 1
    while (index < lines.length && lines[index].trim() && !/^(#{1,3}\s|\s*[-*+]\s+|\d+[.)]\s+|\s*\|.*\|\s*$|---$|\*\*\*$|___$|>)/.test(lines[index].trim())) {
      paragraph.push(lines[index].trim())
      index += 1
    }
    blocks.push(<p key={`paragraph-${blocks.length}`} className="text-sm leading-7 text-white/80">{inline(paragraph.join(' '), `paragraph-${blocks.length}`)}</p>)
  }

  return <div className="space-y-3">{blocks}</div>
}
