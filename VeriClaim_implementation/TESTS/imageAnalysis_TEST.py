import os
from litellm import completion, supports_vision
from dotenv import load_dotenv
import base64

load_dotenv()
api_key = os.environ.get("LLM_API_KEY")
model_name = os.environ.get("LLM_MODEL") or "gemini/gemini-4-hydrogen"


def encode_image(image_path: str) -> str:
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")


base64_image = encode_image(
    "VeriClaim_ressources/Project_data/testing_dossiers/phase_1/"
    "healthy_dossiers/catastrophic_total_loss_healthy/"
    "damage-catastrophic.jpg"
)

expected_structure = {
    "damage_type": "string",
    "zone": "string[brief description of where the damage is]",
    "severity": "string[very low | low | moderate |"
    " moderately high | high | very high | extreme]",
    "details": "string",
}

try:
    message = [
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "analyze this image throughtfully"
                    f"with these exact keys:\n{expected_structure}",
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{base64_image}"
                    },
                },
            ],
        }
    ]
    response = completion(
        model=model_name,
        messages=message,
        api_key=api_key,
        response_format={"type": "json_object"},
    )
except BaseException as e:
    print(f"Error: {BaseException.__name__}\n details: {e}")


# print(supports_vision(model_name))
print(f"Configured model: {model_name}")
print(f"Response: {response.choices[0].message.content}")
