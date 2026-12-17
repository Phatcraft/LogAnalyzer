from lib.converting import converting
from lib.analyze import analyze
from lib.result import result


if __name__ == "__main__":
    print("Converting LANL....")
    converting(auth="./log/auth.txt.gz", red="./log/redteam.txt.gz", out="./json/lanl.jsonl", window=1800)

    print("LLM Running...")
    analyze(path="./json/lanl.jsonl", limit=50, out="./json/result.jsonl")

    result(output="./json/result.jsonl")