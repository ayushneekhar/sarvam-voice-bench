import { useEffect, useState } from 'react'
import { api } from './data'

// The saved audit is independent of whether paid synthesis is configured.
export function useArchive<T>(path: string, saved: T, valid: (data: T) => boolean) {
  const [result, setResult] = useState(saved)
  useEffect(() => {
    let active = true
    api<T>(path).then(data => {
      if (active && valid(data)) setResult(data)
    }).catch(() => { /* Keep the bundled evidence on older servers. */ })
    return () => { active = false }
  }, [path])
  return result
}
