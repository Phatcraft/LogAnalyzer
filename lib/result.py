import json

def result(output):
    with open(output, "r") as file:
        for i, row in enumerate(file):
            line = json.loads(row)
            if len(line["findings"]) > 0:
                print(f"{line["host"]}")
                print(f"{line["findings"][0]["reason"]}")
                for event in line["findings"][0]["events"]:
                    print(f"{event}", end=" | ")
                print("\n")
