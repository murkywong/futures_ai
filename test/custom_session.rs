use std::collections::HashMap;
use std::sync::Arc;

use wreq::cookie::{CookieStore, Jar};
use wreq::header::{HeaderMap, HeaderName, HeaderValue};
use wreq::Client;
use wreq_util::Emulation;

pub async fn chrome_session(
    ipv4: bool,
    headers: Option<HashMap<String, String>>,
    cookies_str: Option<&str>,
) -> Result<(Client, Arc<Jar>), wreq::Error> {
    let mut builder = Client::builder().emulation(Emulation::Chrome147);

    if ipv4 {
        builder = builder.local_addresses(Some(std::net::Ipv4Addr::UNSPECIFIED), None);
    }

    if let Some(h) = headers {
        let mut map = HeaderMap::new();
        for (k, v) in h {
            if let (Ok(name), Ok(val)) = (HeaderName::from_bytes(k.as_bytes()), HeaderValue::from_str(&v)) {
                map.insert(name, val);
            }
        }
        builder = builder.default_headers(map);
    }

    let jar = Arc::new(Jar::default());

    if let Some(cookie_str) = cookies_str {
        jar.add(cookie_str, "https://example.com");
    }

    let client = builder.cookie_provider(jar.clone()).build()?;
    Ok((client, jar))
}


#[tokio::main]
async fn main() -> wreq::Result<()> {
    let (client, _) = chrome_session(false, None, None).await?;
    let resp = client.get("https://ipv6.icanhazip.com/").send().await?;
    println!("状态码: {}", resp.status());
    println!("响应内容: {}", resp.text().await?.trim());
    Ok(())
}