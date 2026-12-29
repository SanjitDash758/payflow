/** No API is wired up. Change this only when real service calls exist. */
export const DATA_MODE: 'none' | 'demo' | 'api' = 'none'

export const DATA_MODE_LABEL = {
  none: 'No backend connected',
  demo: 'Demo data',
  api: 'Backend API',
} as const

export const DISCLAIMER =
  'Engineering demonstration — no real payments or cardholder data are processed.'
