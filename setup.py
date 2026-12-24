from setuptools import setup, find_packages

setup(
    name="stalker-terminal",
    version="0.1.0",
    description="Интерактивный биометрический терминал в стиле sci-fi/horror",
    packages=find_packages(include=["app", "app.*"]),
    python_requires=">=3.11",
    install_requires=[
        "fastapi==0.129.0",
        "opencv-python==4.10.0.84",
        "pydantic==2.12.5",
        "pygame==2.6.1",
        "python-dotenv==1.2.1",
        "sounddevice==0.5.2",
        "uvicorn==0.40.0",
        "numpy==1.26.4",
        "face-recognition==1.3.0",
        "vosk==0.3.45",
        "torch==2.7.1",
        "python-multipart",
        "scipy",
    ],
    entry_points={
        "console_scripts": [
            "stalker-terminal=app.main:main",
        ],
    },
)
