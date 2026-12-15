Run from the repository root with uv and Chromium installed at /usr/bin/chromium.

    uv run scripts/import_music.py --self-test
    uv run scripts/import_music.py minecraft-volume-alpha-2015 --test
    uv run scripts/import_music.py minecraft-volume-alpha-2015
    uv run scripts/import_music.py all

The self-test checks playlist parsing, album cover dimensions, the player, and bilingual search. The live test checks the front cover and samples the start of every MP3 without writing site files. Remove --test to build the album, grid, metadata and social previews. Review git status before publishing. The all command skips completed albums and reports any album whose page, artwork, or streams could not be verified; rerun it after fixing the reported items. Successful HTML fetches are cached under ~/.cache/arash-music.

For a new album, pass its full KHInsider album URL followed by --fa 'Persian name' --artist 'Artist name' --note 'Short Persian description'. Use --cover /path/to/front.jpg for a manual override. Automatic selection prefers front or cover art, tries the full image before the thumbnail, crops it to a square 600px WebP, and skips back, disc, and banner images. If KHInsider art is unavailable, an already imported cover for the same game is reused. Check the art and credits before publishing, especially for compilations. Use --saved DIRECTORY with album.html and numbered track pages 1.html, 2.html etc. plus --cover when source HTML is unavailable. Audio verification needs internet access.
