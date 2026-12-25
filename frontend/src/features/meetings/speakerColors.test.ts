/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, it } from 'vitest'

const css = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf8')

it('FE-05: every speaker colour index of the API (0 to 9) has its own colour', () => {
  const colors = Array.from(
    { length: 10 },
    (_, index) =>
      css.match(
        new RegExp(
          String.raw`\.segment\.speaker-color-${index}:not\(\.active\) \{\s*border-left-color: (#[0-9a-f]{6});`,
        ),
      )?.[1],
  )
  expect(colors).not.toContain(undefined)
  expect(new Set(colors).size).toBe(10)
})
