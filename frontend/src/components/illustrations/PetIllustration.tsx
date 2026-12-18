import type { Species } from '../../api/schema'
import { cn } from '../../lib/cn'
import { speciesLabel } from '../../lib/labels'
import catIcon from './cat112.webp'
import dogIcon from './dog112.webp'

// У рисунков разные прозрачные поля. Выравниваем их по центру без обрезки самих файлов.
const illustrations = {
  cat: { src: catIcon, viewBox: '90 70 360 360' },
  dog: { src: dogIcon, viewBox: '94 111 320 320' },
}

function PawMark() {
  return (
    <g fill="#345e56">
      <ellipse cx="32" cy="40" rx="10" ry="8.5" />
      <ellipse cx="20" cy="29" rx="4" ry="5" transform="rotate(-20 20 29)" />
      <ellipse cx="27.5" cy="22" rx="4" ry="5.2" />
      <ellipse cx="36.5" cy="22" rx="4" ry="5.2" />
      <ellipse cx="44" cy="29" rx="4" ry="5" transform="rotate(20 44 29)" />
    </g>
  )
}

const backgroundClass: Record<Species, string> = {
  dog: 'bg-butter',
  cat: 'bg-sky',
  other: 'bg-mint',
}

const sizeClass = {
  sm: 'size-10 rounded-xl',
  md: 'size-16 rounded-2xl',
  lg: 'size-28 rounded-3xl',
} as const

export interface PetIllustrationProps {
  species: Species
  name?: string
  size?: keyof typeof sizeClass
  className?: string
}

/** Иллюстрация вместо фото: у питомца фото загружает только клиника (БП §6.4). */
export function PetIllustration({ species, name, size = 'md', className }: PetIllustrationProps) {
  const icon = species === 'other' ? null : illustrations[species]
  const label = name ? `${speciesLabel[species]} ${name}` : speciesLabel[species]
  return (
    <span
      role="img"
      aria-label={label}
      className={cn('grid shrink-0 place-items-center', backgroundClass[species], sizeClass[size], className)}
    >
      <svg viewBox={icon?.viewBox ?? '0 0 64 64'} aria-hidden className="size-[82%]">
        {icon ? <image href={icon.src} width={512} height={512} /> : <PawMark />}
      </svg>
    </span>
  )
}
