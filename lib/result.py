import json

def result(output):
    result = []
    with open(output, "r") as file:
        for i, row in enumerate(file):
            line = json.loads(row)
            if len(line["findings"]) > 0:
                log = {
                    "host": line["host"],
                    "reason": line["findings"][0]["reason"],
                    "events": line["findings"][0]["events"]
                }
                result.append(log)
    return result
