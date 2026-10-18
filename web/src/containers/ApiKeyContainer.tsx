import type { AppConfig } from "../api/types";
import { ApiKeyDialog } from "../components/settings/ApiKeyDialog";
import { useApiKey } from "../hooks/useApiKey";

interface Props {
  config: AppConfig;
  onChanged: () => void;
  onClose: () => void;
}

export function ApiKeyContainer({ config, onChanged, onClose }: Props) {
  const key = useApiKey(onChanged);
  return (
    <ApiKeyDialog
      hasKey={config.openai_key_present}
      hint={config.openai_key_hint}
      busy={key.busy}
      error={key.error}
      notice={key.notice}
      onSave={key.save}
      onRemove={key.remove}
      onClose={onClose}
    />
  );
}
