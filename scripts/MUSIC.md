Run from the repository root with uv and Chromium installed at /usr/bin/chromium.

    uv run scripts/import_music.py --self-test
    uv run scripts/import_music.py minecraft-volume-alpha-2015 --test
    uv run scripts/import_music.py minecraft-volume-alpha-2015
    uv run scripts/import_music.py all

The self-test is offline. The live test checks the front cover and samples the start of every MP3 without writing site files. Remove --test to build the album, grid, metadata and social previews. Review git status before publishing. The all command skips completed albums. Use --force with one slug to replace an imported playlist. Network blocks stop the batch. Successful HTML fetches are cached under ~/.cache/arash-music.

For a new album, pass its full KHInsider album URL followed by --fa 'Persian name' --artist 'Artist name' --note 'Short Persian description'. Use --cover /path/to/front.jpg for a manual override. Automatic selection prefers front images and rejects artwork smaller than 400px or more than 10% off square. Check the actual art and credits before publishing, especially for compilations. Use --saved DIRECTORY with album.html and numbered track pages 1.html, 2.html etc. plus --cover when source HTML is unavailable. Audio verification still needs internet access.
