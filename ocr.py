import base64
import json
import mimetypes
import os
from pathlib import Path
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


class OCRFactory:
    def __init__(self, n_thread=2, gpu=False, config_path=None):
        config_file = (
            Path(config_path)
            if config_path
            else Path(__file__).with_name("config.json")
        )
        with config_file.open("r", encoding="utf-8") as file:
            config = json.load(file)

        api_url = config.get("llm_api") or os.environ.get("OPENAI_BASE_URL")
        api_key = config.get("llm_api_key") or os.environ.get("OPENAI_API_KEY")
        model = config.get("llm_model") or os.environ.get("OPENAI_MODEL")
        if not api_url:
            raise ValueError(
                "请在 config.json 的 llm_api 或 OPENAI_BASE_URL 环境变量中设置 OCR 服务地址。"
            )
        if not model:
            raise ValueError(
                "请在 config.json 的 llm_model 或 OPENAI_MODEL 环境变量中设置模型。"
            )

        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.llm = LLM(
            url=api_url,
            header=headers,
            sys_prompt="你是一个 OCR 助手，只输出图像中识别出的文字。",
            model=model,
        )

    def img2Text(self, img_path):
        text = img2text(img_path, self.llm)
        return "" if text.strip() == "<NULL>" else text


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
    if (
        len(image_bytes) >= 12
        and image_bytes[:4] == b"RIFF"
        and image_bytes[8:12] == b"WEBP"
    ):
        return "image/webp"
    if filename:
        extension = Path(filename).suffix.lower()
        if extension in {".heic", ".heif"}:
            return "image/heic" if extension == ".heic" else "image/heif"
        mime_type, _ = mimetypes.guess_type(filename)
        if mime_type and mime_type.startswith("image/"):
            return mime_type
    raise ValueError("无法识别图像格式，请使用 PNG、JPEG、GIF 或 WebP 图像。")


def img2text(img, llm, model=None):
    """输入图像，用 llm 进行识别并返回文本。"""
    return llm.recognize(img, model=model)
