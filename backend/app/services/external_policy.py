"""Central operator gate; per-patient access and consent remain separate checks."""


def operator_enabled(settings, provider):
    reference = (settings.groq_approval_reference if provider == 'groq'
                 else settings.sarvam_approval_reference)
    return bool(settings.provider_mode == 'live' and settings.provider_privacy_approved
                and settings.external_synthetic_testing_enabled and settings.synthetic_data_only
                and reference.strip())
