# Licence of the data in this folder

`cases.json.gz` holds shortened conversations, search results and service descriptions from the **Schema-Guided Dialogue dataset** (Rastogi et al., 2020, https://github.com/google-research-datasets/dstc8-schema-guided-dialogue). The dataset is published under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), and so is this file. Changes: the conversations were cut at the point where an action is due, and each case holds only the services that it uses.

`qwen.json.gz` and `mistral.json.gz` hold the replies that Qwen2.5-7B-Instruct and Mistral-7B-Instruct-v0.3 gave to these conversations, and the outcomes. They are published under the same licence.

The field `gold` in `cases.json.gz` is the reference answer. It is read only by the scorer. Do not show it to an agent.

The MIT licence of the repository covers the code, not this folder.
