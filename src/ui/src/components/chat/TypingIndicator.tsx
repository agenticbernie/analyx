import { motion } from "framer-motion";

export function TypingIndicator() {
  return (
    <div className="flex items-start gap-3">
      <div className="flex items-center gap-1 rounded-2xl bg-bg-muted px-4 py-3">
        {[0, 1, 2].map((i) => (
          <motion.span
            key={i}
            animate={{
              y: [0, -4, 0],
            }}
            transition={{
              duration: 0.6,
              repeat: Infinity,
              delay: i * 0.12,
              ease: "easeInOut",
            }}
            className="inline-block h-1.5 w-1.5 rounded-full bg-text-tertiary"
          />
        ))}
      </div>
    </div>
  );
}