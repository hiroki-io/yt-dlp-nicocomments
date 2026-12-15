local utils = require("mp.utils")

mp.register_event("file-loaded", function()
    local subtitles = {}
    for _, track in ipairs(mp.get_property_native("track-list")) do
        if track.type == "sub" then
            subtitles[#subtitles + 1] = { lang = track.lang, selected = track.selected }
        end
    end
    local state = {
        subtitles = #subtitles > 0 and subtitles or nil,
        fonts_dir = mp.get_property("sub-fonts-dir"),
        vf = mp.get_property("vf"),
    }
    local file = assert(io.open(os.getenv("PROBE_OUTPUT"), "a"))
    file:write(utils.format_json(state), "\n")
    file:close()
end)
