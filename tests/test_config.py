import pytest

from rok_manager.core.config import BotSettings, ConfigError

VALID_ENV = {"DISCORD_BOT_TOKEN": "tajny-token", "DISCORD_GUILD_ID": "123456789012345678"}


def test_valid_config_uses_default_log_level():
    settings = BotSettings.from_env(VALID_ENV)

    assert settings.guild_id == 123456789012345678
    assert settings.log_level == "INFO"


def test_all_missing_values_are_reported_together():
    with pytest.raises(ConfigError) as error:
        BotSettings.from_env({})

    assert error.value.problems == ["Brak DISCORD_BOT_TOKEN", "Brak DISCORD_GUILD_ID"]


@pytest.mark.parametrize("guild_id", ["abc", "-5", "0", "1.5", "²"])
def test_invalid_guild_id_is_rejected(guild_id):
    with pytest.raises(ConfigError, match="DISCORD_GUILD_ID"):
        BotSettings.from_env({**VALID_ENV, "DISCORD_GUILD_ID": guild_id})


def test_invalid_log_level_is_rejected():
    with pytest.raises(ConfigError, match="LOG_LEVEL"):
        BotSettings.from_env({**VALID_ENV, "LOG_LEVEL": "GŁOŚNO"})


def test_token_never_appears_in_repr_or_errors():
    settings = BotSettings.from_env(VALID_ENV)
    with pytest.raises(ConfigError) as error:
        BotSettings.from_env({**VALID_ENV, "DISCORD_GUILD_ID": "abc"})

    assert "tajny-token" not in repr(settings)
    assert "tajny-token" not in str(error.value)
