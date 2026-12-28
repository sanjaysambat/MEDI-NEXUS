import type { Transition, Variants } from "framer-motion";

// One easing + duration scale for the whole product.
export const ease = [0.22, 1, 0.36, 1] as const;
export const duration = { fast: 0.15, base: 0.25, slow: 0.5 } as const;
export const transition: Transition = { duration: duration.base, ease };

export const fadeIn: Variants = { hidden: { opacity: 0 }, show: { opacity: 1, transition } };
export const slideUp: Variants = {
  hidden: { opacity: 0, y: 16 },
  show: { opacity: 1, y: 0, transition: { duration: duration.slow, ease } },
};
export const scaleIn: Variants = { hidden: { opacity: 0, scale: 0.96 }, show: { opacity: 1, scale: 1, transition } };
export const stagger: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.06 } } };
export const modal: Variants = {
  hidden: { opacity: 0, y: 12, scale: 0.98 },
  show: { opacity: 1, y: 0, scale: 1, transition },
  exit: { opacity: 0, y: 8, transition: { duration: duration.fast } },
};
