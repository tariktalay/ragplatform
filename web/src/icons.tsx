const PATHS = {
  menu: 'M3 4h14v12H3zM8 4v12', write: 'M4 16h3l9-9-3-3-9 9zM11 6l3 3', search: 'M9 15A6 6 0 1 0 9 3a6 6 0 0 0 0 12zM13.5 13.5 17 17',
  document: 'M5 2h7l4 4v12H5zM12 2v4h4', shared: 'M7 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM1.500 17c0-3 2.400-5 5.500-5s5.500 2 5.500 5M13 3.400a3 3 0 0 1 0 5.200M15 12.400c2 .7 3.500 2.400 3.500 4.600',
  plus: 'M10 4v12M4 10h12', send: 'M10 16V4M5 9l5-5 5 5', close: 'M5 5l10 10M15 5 5 15', copy: 'M7 7h10v10H7zM13 7V3H3v10h4',
  retry: 'M16 10a6 6 0 1 1-2-4.500M16 3v3.500h-3.500', like: 'M6 9v8H3V9zM6 9l4-7c1.500 0 2 1 2 2.500L11.500 8H16l-1.500 9H6', dislike: 'M14 11V3h3v8zM14 11l-4 7c-1.500 0-2-1-2-2.500L8.500 12H4l1.500-9H14',
  wide: 'M10 17a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM10 13a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', agent: 'M4 4h5v5H4zM11 11h5v5h-5zM9 6.500h4.500V11',
  upload: 'M10 13V3M6 7l4-4 4 4M3 13v4h14v-4', leave: 'M8 3H3v14h5M8 10h9M14 7l3 3-3 3',
}

export function Icon({ name, size = 18 }: { name: keyof typeof PATHS; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}

export const StopIcon = () => <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><rect width="14" height="14" rx="3" fill="currentColor" /></svg>
