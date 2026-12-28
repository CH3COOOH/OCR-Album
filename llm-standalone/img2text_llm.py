'''
实现以下功能：
- 输入图像
- 将图像导入openai兼容的llm，提示词为对图像进行文字识别
- 输出文字
'''

import argparse
import base64
import json
import mimetypes
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


OCR_PROMPT = (
    "请识别图像中的全部文字，按原始顺序输出，不要添加解释。"
    "如果图像中不包含任何文字，则只输出 <NULL>，不要输出其他内容。"
)
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class LLM:
    def __init__(
        self,
        url,
        header,
        sys_prompt,
        model=None,
        timeout=60,
        reasoning_effort="none",
    ):
        """初始化客户端；url 可以是服务基础地址或完整的 completions 地址。"""
        base_url = url.rstrip("/")
        self.url = (
            base_url
            if base_url.endswith("/chat/completions")
            else f"{base_url}/chat/completions"
        )
        self.header = dict(header)
        self.sys_prompt = sys_prompt
        self.model = model
        self.timeout = timeout
        # None 或空字符串表示不发送该字段，交由服务端使用默认值；
        # "none" 表示关闭思考（llama.cpp 与 Magpie 均支持）。
        self.reasoning_effort = reasoning_effort or None

    def recognize(self, img, model=None):
        model_name = model or self.model
        if not model_name:
            raise ValueError("请通过 model 参数或 OPENAI_MODEL 环境变量指定模型。")

        image_url = _image_to_data_url(img)
        request_body = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": self.sys_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": OCR_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url},
                        },
                    ],
                },
            ],
        }
        if self.reasoning_effort:
            request_body["reasoning_effort"] = self.reasoning_effort
        headers = dict(self.header)
        headers.setdefault("Content-Type", "application/json")
        headers.setdefault("Accept", "application/json")
        headers.setdefault("User-Agent", DEFAULT_USER_AGENT)
        request = Request(
            self.url,
            data=json.dumps(request_body).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                response_body = response.read().decode("utf-8")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OCR 请求失败（HTTP {exc.code}）：{detail}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"无法连接 OCR 服务：{exc}") from exc

        try:
            result = json.loads(response_body)
            content = result["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"OCR 服务返回了无法解析的响应：{response_body}") from exc

        if isinstance(content, str):
            return content
        if isinstance(content, list):
            text = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
            if text:
                return text
        raise RuntimeError("OCR 服务响应中没有文字内容。")


def _image_to_data_url(img):
    """接受图片路径、字节数据或二进制文件对象，并编码为 data URL。"""
    filename = None
    if isinstance(img, (str, os.PathLike)):
        filename = os.fspath(img)
        with open(filename, "rb") as image_file:
            image_bytes = image_file.read()
    elif isinstance(img, (bytes, bytearray, memoryview)):
        image_bytes = bytes(img)
    elif hasattr(img, "read"):
        filename = getattr(img, "name", None)
        image_bytes = img.read()
        if not isinstance(image_bytes, bytes):
            raise TypeError("图像文件对象必须以二进制模式打开。")
    else:
        raise TypeError("img 必须是图片路径、字节数据或二进制文件对象。")

    if not image_bytes:
        raise ValueError("图像内容不能为空。")

    mime_type = _detect_mime_type(image_bytes, filename)
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _detect_mime_type(image_bytes, filename=None):
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    if filename:
        mime_type, _ = mimetypes.guess_type(filename)
        if mime_type and mime_type.startswith("image/"):
            return mime_type
    raise ValueError("无法识别图像格式，请使用 PNG、JPEG、GIF 或 WebP 图像。")
        
def img2text(img, llm, model=None):
    """输入图像，用 llm 进行识别并返回文本。"""
    return llm.recognize(img, model=model)


def main():
    parser = argparse.ArgumentParser(description="使用 OpenAI 兼容模型识别图片文字")
    parser.add_argument("image", help="待识别的图片路径")
    parser.add_argument("--api-key", required=True, help="API 密钥")
    parser.add_argument(
        "--url",
        default=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        help="服务基础地址或完整的 chat/completions 地址",
    )
    parser.add_argument(
        "--model",
        default=os.getenv("OPENAI_MODEL"),
        help="模型名称，也可通过 OPENAI_MODEL 设置",
    )
    parser.add_argument("--timeout", type=float, default=60, help="请求超时秒数")
    parser.add_argument(
        "--reasoning-effort",
        choices=["none", "minimal", "low", "medium", "high"],
        default="none",
        help="思考等级，none 表示关闭思考",
    )
    args = parser.parse_args()

    api_key = args.api_key
    if not args.model:
        parser.error("请通过 --model 或 OPENAI_MODEL 环境变量指定模型。")

    llm = LLM(
        args.url,
        {"Authorization": f"Bearer {api_key}"},
        "你是一个准确、忠实的 OCR 助手。如果图像中不含文字，只输出 <NULL>。",
        model=args.model,
        timeout=args.timeout,
        reasoning_effort=args.reasoning_effort,
    )
    print(img2text(args.image, llm))


if __name__ == "__main__":
    main()