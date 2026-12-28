from importlib.metadata import version


def main() -> None:
    app_version = version("experiment-designer")
    print(f"AI Experiment Designer v{app_version}")


if __name__ == "__main__":
    main()