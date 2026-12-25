import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type * as React from "react";

import { cn } from "../lib";

const buttonVariants = cva(
	"inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full text-sm font-bold ring-offset-background transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0",
	{
		variants: {
			variant: {
				default: "bg-accent text-accent-foreground hover:bg-accent/90",
				destructive: "bg-destructive-ink text-destructive-foreground hover:bg-destructive-ink/90",
				// The mockup's `.btn`: the heavier wash (28 %, the token the
				// sidebar's active row also uses), so a button reads heavier
				// than a chip on the lighter wash. Translucent, so a hover
				// cannot simply lower its alpha; mixing a little ink in makes
				// it heavier on both hours.
				outline:
					"bg-sidebar-accent text-foreground hover:bg-[color-mix(in_srgb,var(--color-sidebar-accent),var(--color-foreground)_8%)]",
				secondary:
					"bg-sidebar-accent text-foreground hover:bg-[color-mix(in_srgb,var(--color-sidebar-accent),var(--color-foreground)_8%)]",
				ghost: "hover:bg-secondary hover:text-foreground",
				link: "text-accent-ink underline-offset-4 hover:underline",
			},
			size: {
				default: "h-10 px-4 py-2",
				sm: "h-9 px-3",
				lg: "h-11 px-8",
				icon: "h-10 w-10",
			},
		},
		defaultVariants: {
			variant: "default",
			size: "default",
		},
	},
);

export interface ButtonProps
	extends React.ComponentPropsWithRef<"button">,
		VariantProps<typeof buttonVariants> {
	asChild?: boolean;
}

// React 19 passes `ref` as an ordinary prop — no forwardRef needed.
function Button({ className, variant, size, asChild = false, type, ref, ...props }: ButtonProps) {
	const Comp = asChild ? Slot : "button";
	return (
		<Comp
			// A <button> with no type submits the form it sits in. Actions are
			// the common case here, so default to "button" and let a real submit
			// say so; `asChild` renders someone else's element, which has no type.
			type={asChild ? undefined : (type ?? "button")}
			className={cn(buttonVariants({ variant, size, className }))}
			ref={ref}
			{...props}
		/>
	);
}

export { Button, buttonVariants };
