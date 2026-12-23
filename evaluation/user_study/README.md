# ResearchPilot User Study

## Overview

This user study compares ResearchPilot with DeepSeek V4 Flash in supporting research ideation. Six DSAI students participated in a within-subjects study, with five valid paired records included in the final analysis. Each participant used both tools for 10 minutes per tool.

## Evaluation Dimensions

The questionnaire contains 12 five-point Likert-scale items covering five dimensions:

- Creativity support
- Research idea development
- Understanding of suggestions
- User autonomy
- Overall usefulness

Item C9 was reverse-scored when calculating user autonomy. Higher scores indicate more positive evaluations.

## Files

| File | Description |
| --- | --- |
| `questionnaire.pdf` | User study questionnaire |
| `ratings.csv` | Anonymized participant ratings |
| `analyze.py` | Evaluation analysis script |
| `scored_records.csv` | Calculated dimension scores |
| `dimension_summary.csv` | Dimension-level descriptive statistics |
| `item_summary.csv` | Item-level descriptive statistics |
| `paired_differences.csv` | Individual paired differences |
| `dimension_comparison.pdf` / `.png` | Comparison across the five evaluation dimensions |
| `item_differences.pdf` | Item-level paired differences |
| `paired_changes.pdf` | Individual changes in creativity support and user autonomy |

## Reproducing the Analysis

Run the following command from this directory:

```bash
python analyze.py
```

## Main Findings

ResearchPilot received higher ratings for creativity support (4.67 vs. 3.93), while DeepSeek V4 Flash received higher ratings for user autonomy (4.80 vs. 3.40). The other three dimensions showed similar average scores.

These findings informed subsequent improvements to ResearchPilot's interaction design, particularly the introduction of user-defined research idea assessment.

## Limitations

Due to the small sample size, the analysis is descriptive and no statistical significance tests were conducted. The results reflect participants' perceived experiences rather than objective research idea quality. The study evaluated an earlier version of ResearchPilot, before the introduction of the user-defined research idea assessment feature.
