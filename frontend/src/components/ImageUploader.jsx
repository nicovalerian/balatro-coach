import { useEffect, useMemo } from "react";
import { AnimatePresence, m, useReducedMotion } from "motion/react";
import { X } from "lucide-react";
import { SPRING, dealIn } from "@/lib/motion";

export const MAX_FILES = 3;

/**
 * Appends image files to the current selection, capped at MAX_FILES.
 * Returns the new list and a note naming anything that was left out.
 */
export function addImageFiles(files, incomingFiles) {
  const incoming = Array.from(incomingFiles ?? []);
  const images = incoming.filter((file) => file?.type?.startsWith("image/"));
  const notImages = incoming.length - images.length;
  const remainingSlots = Math.max(0, MAX_FILES - files.length);
  const added = images.slice(0, remainingSlots);
  const overCap = images.length - added.length;

  const notes = [];
  if (overCap > 0) notes.push(`Only ${MAX_FILES} screenshots fit in one message, so ${overCap} ${overCap === 1 ? "was" : "were"} left out.`);
  if (notImages > 0) notes.push(`${notImages} ${notImages === 1 ? "file isn't an image" : "files aren't images"} and ${notImages === 1 ? "was" : "were"} skipped.`);

  return { files: added.length > 0 ? [...files, ...added] : files, note: notes.join(" ") };
}

// Window-level paste handler, so screenshots can be pasted whether or not the
// uploader panel is open.
export function useClipboardImages(onImages) {
  useEffect(() => {
    const onPaste = (event) => {
      const pastedFiles = Array.from(event.clipboardData?.items ?? [])
        .filter((entry) => entry.kind === "file" && entry.type.startsWith("image/"))
        .map((entry) => entry.getAsFile())
        .filter(Boolean);

      if (pastedFiles.length > 0) onImages(pastedFiles);
    };

    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [onImages]);
}

// Object identity is the only thing that tells two pasted "image.png" files apart.
const fileKeys = new WeakMap();
let keyCounter = 0;
function keyFor(file) {
  if (!fileKeys.has(file)) fileKeys.set(file, `shot-${++keyCounter}`);
  return fileKeys.get(file);
}

/** The screenshots waiting to be sent, shown inside the composer. */
export default function ComposerAttachments({ files = [], onRemove }) {
  const reduceMotion = useReducedMotion();

  const previews = useMemo(() => files.map((file) => ({ file, url: URL.createObjectURL(file) })), [files]);

  useEffect(
    () => () => {
      previews.forEach((preview) => URL.revokeObjectURL(preview.url));
    },
    [previews]
  );

  if (files.length === 0) return null;

  return (
    <ul className="flex flex-wrap gap-3 px-2 pb-1 pt-3" aria-label={`Screenshots to send, ${files.length} of ${MAX_FILES}`}>
      <AnimatePresence initial={false}>
        {previews.map((preview, index) => (
          <m.li
            key={keyFor(preview.file)}
            initial={reduceMotion ? false : dealIn.initial}
            animate={dealIn.animate}
            exit={reduceMotion ? undefined : dealIn.exit}
            transition={SPRING}
            className="composer-thumb"
          >
            <img src={preview.url} alt={`Screenshot ${index + 1}: ${preview.file.name}`} title={preview.file.name} />
            <button
              type="button"
              className="composer-thumb-remove"
              onClick={() => onRemove(index)}
              aria-label={`Remove screenshot ${index + 1}`}
            >
              <span aria-hidden="true">
                <X className="h-3 w-3" strokeWidth={3} />
              </span>
            </button>
          </m.li>
        ))}
      </AnimatePresence>
    </ul>
  );
}
