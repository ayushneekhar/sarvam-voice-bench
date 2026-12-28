// Trace a minimum edit path so insertions don't shift the rest of a sentence.
export function compare(left: string[], right: string[]) {
  const normalize = (word: string) =>
    word
      .normalize('NFC')
      .toLowerCase()
      .replace(/[\p{P}\p{S}]/gu, '')
  return compareExact(left.map(normalize), right.map(normalize))
}

export function compareExact(left: string[], right: string[]) {
  const cost = Array.from({ length: left.length + 1 }, (_, i) =>
    Array.from({ length: right.length + 1 }, (_, j) => i + j),
  )
  for (let i = 1; i <= left.length; i++) {
    for (let j = 1; j <= right.length; j++) {
      cost[i][j] = Math.min(
        cost[i - 1][j] + 1,
        cost[i][j - 1] + 1,
        cost[i - 1][j - 1] + Number(left[i - 1] !== right[j - 1]),
      )
    }
  }
  const removed = new Set<number>()
  const added = new Set<number>()
  let i = left.length,
    j = right.length
  const rate = cost[i][j] / (i || 1)
  while (i || j) {
    if (i && j && left[i - 1] === right[j - 1]) {
      i--
      j--
    } else if (i && cost[i][j] === cost[i - 1][j] + 1) removed.add(--i)
    else if (j && cost[i][j] === cost[i][j - 1] + 1) added.add(--j)
    else {
      removed.add(--i)
      added.add(--j)
    }
  }
  return { removed, added, rate }
}
export const words = (text: string) =>
  (text.match(/\S+/gu) || []).filter((word) => /[\p{L}\p{N}\p{M}]/u.test(word))

export const spokenText = (script: string) =>
  script
    .replace(/<[^>]*>|\[[^\]]*\]/g, ' ')
    .trim()
    .replace(/\s+/g, ' ')
