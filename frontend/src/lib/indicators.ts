export type Series = { time: number; value: number }[]

export function sma(values: number[], n: number): (number | null)[] {
  const out: (number | null)[] = []
  let sum = 0
  for (let i = 0; i < values.length; i++) {
    sum += values[i]
    if (i >= n) sum -= values[i - n]
    out.push(i >= n - 1 ? sum / n : null)
  }
  return out
}

export function ema(values: number[], n: number): (number | null)[] {
  const out: (number | null)[] = []
  const k = 2 / (n + 1)
  let prev: number | null = null
  for (let i = 0; i < values.length; i++) {
    if (i < n - 1) {
      out.push(null)
      continue
    }
    if (prev === null) {
      prev = values.slice(0, n).reduce((a, b) => a + b, 0) / n
    } else {
      prev = values[i] * k + prev * (1 - k)
    }
    out.push(prev)
  }
  return out
}

export function bollinger(values: number[], n = 20, mult = 2) {
  const mid = sma(values, n)
  const upper: (number | null)[] = []
  const lower: (number | null)[] = []
  for (let i = 0; i < values.length; i++) {
    const m = mid[i]
    if (m == null) {
      upper.push(null)
      lower.push(null)
      continue
    }
    const seg = values.slice(i - n + 1, i + 1)
    const sd = Math.sqrt(seg.reduce((a, v) => a + (v - m) ** 2, 0) / n)
    upper.push(m + mult * sd)
    lower.push(m - mult * sd)
  }
  return { mid, upper, lower }
}

export function rsi(values: number[], n = 14): (number | null)[] {
  const out: (number | null)[] = [null]
  let gain = 0
  let loss = 0
  for (let i = 1; i < values.length; i++) {
    const ch = values[i] - values[i - 1]
    const g = Math.max(ch, 0)
    const l = Math.max(-ch, 0)
    if (i <= n) {
      gain += g
      loss += l
      if (i === n) {
        gain /= n
        loss /= n
        out.push(loss === 0 ? 100 : 100 - 100 / (1 + gain / loss))
      } else out.push(null)
    } else {
      gain = (gain * (n - 1) + g) / n
      loss = (loss * (n - 1) + l) / n
      out.push(loss === 0 ? 100 : 100 - 100 / (1 + gain / loss))
    }
  }
  return out
}

export function macd(values: number[], fast = 12, slow = 26, signal = 9) {
  const ef = ema(values, fast)
  const es = ema(values, slow)
  const line = values.map((_, i) => (ef[i] != null && es[i] != null ? (ef[i] as number) - (es[i] as number) : null))
  const valid = line.filter((v) => v != null) as number[]
  const sigValid = ema(valid, signal)
  const sig: (number | null)[] = []
  let j = 0
  for (let i = 0; i < line.length; i++) {
    if (line[i] == null) sig.push(null)
    else sig.push(sigValid[j++] ?? null)
  }
  const hist = line.map((v, i) => (v != null && sig[i] != null ? v - (sig[i] as number) : null))
  return { line, signal: sig, hist }
}

export function zip(times: number[], vals: (number | null)[]) {
  const out: { time: number; value: number }[] = []
  for (let i = 0; i < times.length; i++) if (vals[i] != null && Number.isFinite(vals[i] as number)) out.push({ time: times[i], value: vals[i] as number })
  return out
}
