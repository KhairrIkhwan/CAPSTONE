/** Combine conditional class names and resolve conflicting Tailwind utilities. */

import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
export const cn = (...args: ClassValue[]) => twMerge(clsx(args));
