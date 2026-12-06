[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$base = 'http://127.0.0.1:8000/api'

function Try-Call($method, $uri, $headers, $body) {
    $params = @{ Method = $method; Uri = $uri; ContentType = 'application/json; charset=utf-8'; UseBasicParsing = $true }
    if ($headers) { $params.Headers = $headers }
    if ($body)    { $params.Body = [System.Text.Encoding]::UTF8.GetBytes($body) }
    try { Invoke-RestMethod @params }
    catch {
        $code = [int]$_.Exception.Response.StatusCode
        $msg = $_.ErrorDetails.Message
        "HTTP $code : $msg"
    }
}
