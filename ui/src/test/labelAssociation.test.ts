/**
 * A label must point at a control that actually exists.
 *
 * `jsx-a11y/label-has-associated-control` accepts a `htmlFor` attribute on its
 * own — it does not check that anything carries the matching `id`. That makes
 * it possible to silence the rule with an association that does nothing, which
 * leaves the field exactly as unnamed as before. This test closes that hole by
 * reading the JSX source: every `htmlFor={expr}` must have an `id={expr}` in
 * the same file.
 */
import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

const SRC_ROOT = join(__dirname, '..')

function tsxFiles(dir: string): string[] {
  const found: string[] = []
  for (const entry of readdirSync(dir)) {
    if (entry === 'node_modules' || entry === '__pycache__') continue
    const full = join(dir, entry)
    if (statSync(full).isDirectory()) {
      found.push(...tsxFiles(full))
    } else if (entry.endsWith('.tsx')) {
      found.push(full)
    }
  }
  return found
}

// Brace-balanced on purpose: a naive `\{.+?\}` truncates `${uid}-slug` at the
// first inner brace and then compares a prefix that also appears in every id,
// which silently hides a dangling htmlFor.
const EXPR = /\{((?:[^{}]|\{[^{}]*\})*)\}/g

function attributeValues(source: string, attribute: string): string[] {
  const values: string[] = []
  const pattern = new RegExp(`\\b${attribute}=`, 'g')
  let match: RegExpExecArray | null
  while ((match = pattern.exec(source))) {
    EXPR.lastIndex = match.index + match[0].length
    const expr = EXPR.exec(source)
    if (expr && expr.index === match.index + match[0].length) {
      values.push(expr[1].trim())
    }
  }
  return values
}

function labelHtmlForTargets(source: string): string[] {
  const targets: string[] = []
  const pattern = /\bhtmlFor=/g
  let match: RegExpExecArray | null
  while ((match = pattern.exec(source))) {
    const tagStart = source.lastIndexOf('<', match.index)
    if (tagStart < 0 || !source.startsWith('<label', tagStart)) continue
    EXPR.lastIndex = match.index + match[0].length
    const expr = EXPR.exec(source)
    if (expr && expr.index === match.index + match[0].length) targets.push(expr[1].trim())
  }
  return targets
}

describe('label associations', () => {
  const files = tsxFiles(SRC_ROOT)

  it('finds the component sources', () => {
    expect(files.length).toBeGreaterThan(50)
  })

  it('every htmlFor has a matching id in the same file', () => {
    const orphans: string[] = []
    for (const file of files) {
      const source = readFileSync(file, 'utf8')
      const ids = new Set(attributeValues(source, 'id'))
      for (const target of labelHtmlForTargets(source)) {
        if (!ids.has(target)) {
          orphans.push(`${file.replace(`${SRC_ROOT}/`, '')} htmlFor={${target}}`)
        }
      }
    }

    expect(orphans, `labels pointing at nothing:\n${orphans.join('\n')}`).toEqual([])
  })
})
