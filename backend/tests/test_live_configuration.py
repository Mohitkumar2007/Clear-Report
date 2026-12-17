import importlib.util

import pytest

from app.core.config import ROOT, Settings

spec = importlib.util.spec_from_file_location('configure_live_script', ROOT / 'backend/scripts/configure_live.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def environment(tmp_path, with_keys=True):
    path = tmp_path / '.env'
    path.write_text('APP_SECRET=synthetic-test-secret-with-more-than-32-characters\n'
                    'PROVIDER_MODE=mock\nSYNTHETIC_DATA_ONLY=true\n'
                    + ('GROQ_API_KEY=synthetic-groq-key\nSARVAM_API_KEY=synthetic-sarvam-key\n'
                       if with_keys else ''), encoding='utf-8')
    return path


def test_explicit_activation_preserves_keys_and_synthetic_boundary(tmp_path):
    path = environment(tmp_path)
    module.configure(path, 'test-groq-approval', 'test-sarvam-approval')
    config = Settings(_env_file=path)
    assert config.provider_mode == 'live'
    assert config.synthetic_data_only is True
    assert config.groq_chat_enabled and config.sarvam_stt_enabled and config.sarvam_tts_enabled
    assert config.groq_api_key.get_secret_value() == 'synthetic-groq-key'
    assert config.sarvam_api_key.get_secret_value() == 'synthetic-sarvam-key'
    module.configure(path, disable=True)
    disabled = Settings(_env_file=path)
    assert disabled.provider_mode == 'mock' and not disabled.groq_chat_enabled
    assert disabled.groq_api_key.get_secret_value() == 'synthetic-groq-key'


@pytest.mark.parametrize('with_keys', [True, False])
def test_missing_approval_or_keys_cannot_modify_environment(tmp_path, with_keys):
    path = environment(tmp_path, with_keys)
    original = path.read_bytes()
    with pytest.raises(ValueError):
        module.configure(path, 'test-groq-approval' if not with_keys else '', 'test-sarvam-approval')
    assert path.read_bytes() == original
    assert not path.with_name('.env.pending').exists()
