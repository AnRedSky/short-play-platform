"""注册表与配置文件测试：加载、动态新增、切换、停用、边界。"""

import json

import pytest

from app.infrastructure.llm.config import ModelConfig, parse_config_document, parse_model_config
from app.infrastructure.llm.errors import LLMNotConfiguredError
from app.infrastructure.llm.registry import ModelRegistry

CONFIG_YAML = """
default_model: gpt-4o-mini
models:
  - name: gpt-4o-mini
    provider: openai
    model: gpt-4o-mini
    timeout: 30
    max_retries: 1
    extra:
      api_key_env: OPENAI_API_KEY
    params:
      temperature: 0.7
  - name: claude-sonnet
    provider: anthropic
    model: claude-3-5-sonnet-latest
    extra:
      api_key_env: ANTHROPIC_API_KEY
  - name: disabled-model
    provider: openai
    model: gpt-4o
    enabled: false
"""

CONFIG_JSON = json.dumps(
    {
        "default_model": "gpt-4o-mini",
        "models": [
            {
                "name": "gpt-4o-mini",
                "provider": "openai",
                "model": "gpt-4o-mini",
                "extra": {"api_key_env": "OPENAI_API_KEY"},
            }
        ],
    }
)


def _write(tmp_path, content: str, name: str = "llm_models.yaml"):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_load_yaml_config_registers_models(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_YAML))
    assert registry.names() == ["gpt-4o-mini", "claude-sonnet"]
    assert registry.default_model() == "gpt-4o-mini"
    config = registry.get("gpt-4o-mini")
    assert config.provider == "openai"
    assert config.params["temperature"] == 0.7
    assert config.extra["api_key_env"] == "OPENAI_API_KEY"


def test_load_json_config_works_the_same(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_JSON, "llm_models.json"))
    assert registry.names() == ["gpt-4o-mini"]
    assert registry.default_model() == "gpt-4o-mini"


def test_new_model_can_be_added_at_runtime(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_YAML))
    registry.register(
        ModelConfig(name="qwen-plus", provider="dashscope", model="qwen-plus"),
        default=True,
    )
    assert registry.default_model() == "qwen-plus"
    assert "qwen-plus" in registry.names()


def test_default_model_can_be_switched(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_YAML))
    registry.set_default("claude-sonnet")
    assert registry.default_model() == "claude-sonnet"


def test_switching_to_unknown_model_is_rejected(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_YAML))
    with pytest.raises(LLMNotConfiguredError):
        registry.set_default("not-registered")


def test_disabled_model_cannot_be_used(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_YAML))
    with pytest.raises(LLMNotConfiguredError):
        registry.get("disabled-model")
    assert "disabled-model" not in registry.names()
    assert "disabled-model" in [item.name for item in registry.list_models(enabled_only=False)]


def test_unregistering_default_model_promotes_another(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_YAML))
    registry.unregister("gpt-4o-mini")
    assert registry.default_model() == "claude-sonnet"


def test_update_changes_only_named_fields(tmp_path) -> None:
    registry = ModelRegistry()
    registry.load_file(_write(tmp_path, CONFIG_YAML))
    updated = registry.update("gpt-4o-mini", timeout=90.0)
    assert updated.timeout == 90.0
    assert updated.params["temperature"] == 0.7
    assert updated.max_retries == 1


def test_update_of_unknown_model_is_rejected(tmp_path) -> None:
    registry = ModelRegistry()
    with pytest.raises(LLMNotConfiguredError):
        registry.update("missing", timeout=10.0)


def test_reload_replaces_previous_entries(tmp_path) -> None:
    path = _write(tmp_path, CONFIG_YAML)
    registry = ModelRegistry()
    registry.load_file(path)
    registry.register(ModelConfig(name="temporary", provider="openai", model="gpt-4o"))
    path.write_text(CONFIG_YAML.replace("claude-sonnet", "claude-3-5-haiku"), encoding="utf-8")
    registry.reload_file(path)
    assert "temporary" not in registry.names()
    assert "claude-3-5-haiku" in registry.names()


def test_missing_config_file_is_reported(tmp_path) -> None:
    registry = ModelRegistry()
    with pytest.raises(LLMNotConfiguredError):
        registry.load_file(tmp_path / "absent.yaml")


def test_config_without_models_list_is_reported(tmp_path) -> None:
    registry = ModelRegistry()
    with pytest.raises(LLMNotConfiguredError):
        registry.load_file(_write(tmp_path, "default_model: x\n"))


def test_config_with_unknown_default_is_reported(tmp_path) -> None:
    registry = ModelRegistry()
    with pytest.raises(LLMNotConfiguredError):
        registry.load_file(_write(tmp_path, CONFIG_YAML.replace("gpt-4o-mini", "absent-model", 1)))


def test_config_with_unknown_provider_is_reported(tmp_path) -> None:
    registry = ModelRegistry()
    with pytest.raises(LLMNotConfiguredError):
        registry.load_file(
            _write(tmp_path, CONFIG_YAML.replace("provider: openai", "provider: nope"))
        )


def test_model_without_name_is_rejected() -> None:
    with pytest.raises(LLMNotConfiguredError, match="name"):
        parse_model_config({"provider": "openai", "model": "gpt-4o"})


def test_model_without_provider_is_rejected() -> None:
    with pytest.raises(LLMNotConfiguredError, match="provider"):
        parse_model_config({"name": "x", "model": "gpt-4o"})


def test_model_without_model_id_is_rejected() -> None:
    with pytest.raises(LLMNotConfiguredError, match="model"):
        parse_model_config({"name": "x", "provider": "openai"})


def test_document_must_be_object() -> None:
    with pytest.raises(LLMNotConfiguredError):
        parse_config_document(["not", "a", "mapping"])  # type: ignore[arg-type]


def test_api_key_is_read_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("LLM_TEST_KEY", "sk-env")
    config = ModelConfig(
        name="x", provider="openai", model="gpt-4o", extra={"api_key_env": "LLM_TEST_KEY"}
    )
    assert config.resolved_api_key() == "sk-env"


def test_missing_environment_key_yields_empty_string(monkeypatch) -> None:
    monkeypatch.delenv("LLM_ABSENT_KEY", raising=False)
    config = ModelConfig(
        name="x", provider="openai", model="gpt-4o", extra={"api_key_env": "LLM_ABSENT_KEY"}
    )
    assert config.resolved_api_key() == ""


def test_registry_reports_emptiness() -> None:
    registry = ModelRegistry()
    assert len(registry) == 0
    with pytest.raises(LLMNotConfiguredError):
        registry.default_model()
