.pragma library

var PLUGIN_ID = "io.github.markoalleno.aerials"

function pluginDirFromUrl(url) {
  var path = String(url || "").replace(/^file:\/\//, "")
  try {
    path = decodeURIComponent(path)
  } catch (e) {}
  return path.replace(/\/$/, "")
}

function displayText(value, fallback) {
  var text = String(value == null ? "" : value)
  text = text.replace(/[\x00-\x1F<>&]/g, " ").replace(/\s+/g, " ").trim()
  if (text.length > 200)
    text = text.slice(0, 200)
  return text || fallback || "Aerials"
}

function command(pluginDir, args) {
  var cmd = ["env", "PYTHONPATH=" + pluginDir, "python3", "-m", "omarchy_aerials"]
  for (var i = 0; i < args.length; i++)
    cmd.push(String(args[i]))
  return cmd
}
