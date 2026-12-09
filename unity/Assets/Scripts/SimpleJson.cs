using System;
using System.Globalization;
using System.Text;

/// <summary>Minimal JSON builder so telemetry does not depend on Newtonsoft.</summary>
public static class SimpleJson
{
    public static string Escape(string value)
    {
        if (string.IsNullOrEmpty(value))
            return "";
        var sb = new StringBuilder(value.Length + 8);
        foreach (var ch in value)
        {
            switch (ch)
            {
                case '\\': sb.Append("\\\\"); break;
                case '"': sb.Append("\\\""); break;
                case '\n': sb.Append("\\n"); break;
                case '\r': sb.Append("\\r"); break;
                case '\t': sb.Append("\\t"); break;
                default:
                    if (ch < 32)
                        sb.Append("\\u").Append(((int)ch).ToString("x4"));
                    else
                        sb.Append(ch);
                    break;
            }
        }
        return sb.ToString();
    }

    public static string Str(string value) => "\"" + Escape(value ?? "") + "\"";
    public static string Bool(bool value) => value ? "true" : "false";
    public static string Num(float value) => value.ToString("G9", CultureInfo.InvariantCulture);
    public static string Num(double value) => value.ToString("G9", CultureInfo.InvariantCulture);
    public static string Num(int value) => value.ToString(CultureInfo.InvariantCulture);
    public static string Num(long value) => value.ToString(CultureInfo.InvariantCulture);

    public static string IsoUtc(DateTime utc) => utc.ToUniversalTime().ToString("o", CultureInfo.InvariantCulture);
}
