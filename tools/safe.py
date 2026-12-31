# usage: python3 safe.py new.json
import json,re,sys
BAD=r"\b(kill\w*|dead\w*|death\w*|die[sd]?|dying|shoot\w*|shot|guns?|weapons?|military|war|wars|attack\w*|bomb\w*|crash\w*|injur\w*|hurt\w*|crime\w*|criminal|arrest\w*|police|lawsuits?|su(e|ed|es|ing)|court|fraud\w*|scam\w*|hack\w*|breach\w*|recall\w*|drugs?|vaccine\w*|disease\w*|cancer|obes\w*|weight|diet\w*|alcohol\w*|beers?|wines?|liquor|tobacco|vap(e|es|ing)|cannabis|marijuana|casinos?|gambl\w*|bet|bets|betting|sex\w*|layoffs?|fired|job cuts|bankrupt\w*|president\w*|congress|senate|election\w*|government|tariffs?|protest\w*|abus\w*|violen\w*|horror|scary|R-rated|PG-13|TV-14|TV-MA|mature|limited time|hurry|mystery|bull(y|ies|ied|ying)|rumou?r\w*|reportedly|newspaper reported|reports? said|considering|in talks|on track to|sources said|thinking about)\b"
new=json.load(open(sys.argv[1]))
hits=[(n["t"],m.group(0)) for n in new for k in ("head","rhead","body","why","q") for m in re.finditer(BAD,n.get(k,""),re.I)]
print(hits or "CLEAN")
