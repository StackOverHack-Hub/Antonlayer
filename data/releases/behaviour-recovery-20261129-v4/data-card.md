# History-support recovery study

{
  "dataset_hash": "eea892ce07a957f3a618ef424ae05e378085f03d18a7a5fae1707de095860668",
  "counts": {
    "test": 552,
    "train": 6819,
    "validation_calibration": 273,
    "validation_selection": 267
  },
  "provenance_counts": {
    "observed_llm": 327,
    "observed_script": 384,
    "simulated_trace": 7200
  },
  "observed_human_sessions": 0
}

5222 prior or matched recovery samples are training-only. All calibration, selection and test scenarios use new seeds. Linked groups stay together. Human traces are simulated proxies. Fresh invoice-note-v2 scenarios are reserved for test. Older training-only records contain that note format, so this is not a novel-format holdout. Metrics condition on accepted sessions; all attempted outcomes remain audited.
