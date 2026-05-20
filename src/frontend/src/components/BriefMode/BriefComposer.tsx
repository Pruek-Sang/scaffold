import { Send } from "lucide-react";
import type { FC } from "react";

interface BriefComposerProps {
  inputValue: string;
  isPending: boolean;
  inputRef: React.RefObject<HTMLTextAreaElement | null>;
  onInputChange: (event: React.ChangeEvent<HTMLTextAreaElement>) => void;
  onKeyDown: (event: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  onSubmit: () => void;
}

export const BriefComposer: FC<BriefComposerProps> = ({
  inputValue,
  isPending,
  inputRef,
  onInputChange,
  onKeyDown,
  onSubmit,
}) => {
  return (
    <form
      className="brief-composer"
      aria-label="Brief message composer"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <label className="sr-only" htmlFor="brief-input">
        Describe the house brief
      </label>
      <textarea
        id="brief-input"
        ref={inputRef}
        data-testid="brief-input"
        value={inputValue}
        rows={1}
        placeholder="พิมพ์ brief บ้าน เช่น บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว..."
        disabled={isPending}
        onChange={onInputChange}
        onKeyDown={onKeyDown}
      />
      <button
        type="submit"
        data-testid="brief-send-button"
        disabled={!inputValue.trim() || isPending}
        aria-label="Send brief"
      >
        <Send aria-hidden="true" size={18} />
      </button>
    </form>
  );
};
