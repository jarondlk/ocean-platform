"""The six published research workflows and the questions that name them."""

QUESTIONS = {
    "fish_frequency": (
        "Show the top 10 fish by detection frequency, with yearly and seasonal changes",
        "Which fish are detected most frequently by year and season",
        "Show top fish detection frequencies",
        "検出頻度が高い魚の上位10種と、年別・季節別の変化を示してください。",
    ),
    "temperature_comparison": (
        "Compare fish detection frequency in high and low SST conditions and show a representative series",
        "Which fish have contrasting detection frequencies in high and low SST",
        "Show fish temperature comparisons",
        "高いSSTと低いSSTの条件で魚の検出頻度を比較し、代表的な時系列を示してください。",
    ),
    "monthly_spatial": (
        "Show the best-covered month and sardine detections by area",
        "Which month has the most sampled areas and what are the sardine counts",
        "Show monthly sardine coverage",
    ),
    "spatial_temperature": (
        "Show temperature conditions for sampled areas with and without sardine detections",
        "Compare SST conditions in sardine-positive and sampled-negative areas",
        "Show spatial sardine temperature bins",
    ),
    "distribution_change": (
        "Show the three fish with the largest endpoint distribution changes",
        "Which three fish have the biggest distribution changes",
        "Compare endpoint fish distributions",
    ),
    "follow_through": (
        "Follow the same three fish through the intermediate years with SST",
        "Show intermediate-year changes and SST for the endpoint fish panel",
        "Show the fixed fish panel with SST",
    ),
}
SST_INTENTS = {"temperature_comparison", "spatial_temperature", "follow_through"}
