import { isLanguage, messages, translate, type Language, type MessageKey, useUIStrings } from '@cortex/ui'
import { useSyncExternalStore } from 'react'
import { productMessages } from './messages'

function initialLanguage(): Language {
  try {
    const saved = localStorage.getItem('cortex.language')
    return isLanguage(saved) ? saved : 'tr'
  } catch { return 'tr' }
}

// One application preference also drives the common UIProvider language context.
let currentLanguage = initialLanguage()
const listeners = new Set<() => void>()
export const getCortexLanguage = () => currentLanguage
export function setCortexLanguage(language: Language) {
  if (!isLanguage(language) || currentLanguage === language) return
  currentLanguage = language
  try { localStorage.setItem('cortex.language', language) } catch { /* in-memory preference */ }
  for (const listener of listeners) listener()
}
const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
export function useCortexLanguage() {
  return useSyncExternalStore(subscribe, getCortexLanguage, () => 'tr' as Language)
}
export const locale = () => currentLanguage === 'tr' ? 'tr-TR' : 'en-US'

type Params = Record<string, unknown>
type Resource = Record<string, string>
export function text(key: string, params: Params = {}, language = getCortexLanguage()): string {
  const values = Object.fromEntries(Object.entries(params).map(([name, value]) =>
    [name, typeof value === 'number' ? new Intl.NumberFormat(language === 'tr' ? 'tr-TR' : 'en-US').format(value) : String(value ?? '')]))
  if (Object.hasOwn(messages.tr, key)) return translate(language, key as MessageKey, values)
  const template = (productMessages[language] as Resource)[key] ?? (productMessages.tr as Resource)[key] ?? key
  return template.replace(/\{(\w+)\}/g, (match, name: string) => Object.hasOwn(values, name) ? values[name] : match)
}
export function useCortexStrings() {
  const { language } = useUIStrings()
  return { language, t: (key: string, params?: Params) => text(key, params, language) }
}

// Messages retained by an asynchronous form/stream are presentation values.
// Preserve raw provider diagnostics and translate only known static messages.
const knownMessages = new Map<string, string>()
for (const language of ['tr', 'en'] as const) {
  for (const [key, value] of Object.entries({ ...messages[language], ...productMessages[language] })) {
    if (!value.includes('{')) knownMessages.set(value, key)
  }
}
export function displayMessage(message: string | undefined) {
  return message === undefined ? undefined : text(knownMessages.get(message) ?? message)
}
export function numberFormatter(options?: Intl.NumberFormatOptions) {
  const formats = { tr: new Intl.NumberFormat('tr-TR', options), en: new Intl.NumberFormat('en-US', options) }
  return { format: (value: number) => formats[getCortexLanguage()].format(value) }
}
export function dateFormatter(options?: Intl.DateTimeFormatOptions) {
  const formats = { tr: new Intl.DateTimeFormat('tr-TR', options), en: new Intl.DateTimeFormat('en-US', options) }
  return { format: (value: Date) => formats[getCortexLanguage()].format(value) }
}
