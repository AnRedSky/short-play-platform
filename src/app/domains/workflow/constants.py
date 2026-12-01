"""Workflow domain constants and the built-in template.

内置模板只描述「做哪几件事、按什么顺序」，不点名供应商与模型：模型由企业配置
在派发时解析，模板一旦写死演示模型，生产环境就会出现「模板能建、任务必失败」
的假可用状态（SUP-06）。
"""

DEFAULT_WORKFLOW_CODE = "episode-production"
DEFAULT_NODE_MAX_ATTEMPTS = 3
DEFAULT_LEASE_SECONDS = 90
RETRY_BASE_SECONDS = 5
MAX_BACKOFF_SECONDS = 300

DISPATCH_TOPIC = "workflow.run.dispatch"

# A minimal, real production chain: script -> shot list -> key art.
# 节点只声明能力与提示词；model_code / provider_code 留空表示「按企业主模型路由派发」，
# 未配置可用模型时节点显式失败，不做任何静默降级。
DEFAULT_TEMPLATE: dict = {
    "nodes": [
        {
            "key": "script_draft",
            "type": "generation",
            "depends_on": [],
            "payload": {
                "capability": "text_generation",
                "prompt": "Draft the episode script from the project brief.",
            },
        },
        {
            "key": "shot_breakdown",
            "type": "generation",
            "depends_on": ["script_draft"],
            "payload": {
                "capability": "text_generation",
                "prompt": "Break the approved script into a shot list.",
            },
        },
        {
            "key": "key_art",
            "type": "generation",
            "depends_on": ["shot_breakdown"],
            "payload": {
                "capability": "image_generation",
                "prompt": "Key art for the episode, vertical poster composition.",
                "parameters": {"width": 1024, "height": 1536},
            },
        },
    ]
}
