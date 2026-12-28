import { useEffect, useState } from 'react'
import { api } from './data'

export async function loadArchive<T>(path: string, saved: T, valid: (data: T) => boolean): Promise<T> {
  try {
    const data = await api<T>(path)
    if (valid(data)) return data
  } catch {
    // Static hosts may return the HTML app shell for a missing API route.
  }
  return saved
}

// The saved audit is independent of whether paid synthesis is configured.
export function useArchive<T>(path: string, saved: T, valid: (data: T) => boolean) {
  const [result, setResult] = useState(saved)
  useEffect(() => {
    let active = true
    loadArchive(path, saved, valid).then(data => {
      if (active) setResult(data)
    })
    return () => { active = false }
  }, [path])
  return result
}
