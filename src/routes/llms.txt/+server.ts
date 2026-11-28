import { createLlmsTxtHandler } from 'yaxa-svelte/seo';
import { siteConfig } from '#lib/site.config';
import { ALL_TRACKS } from '#lib/data/curriculum/index';

export const prerender = true;

export const GET = createLlmsTxtHandler({
	config: siteConfig,
	sections: [
		{
			title: 'Curriculum Tracks',
			links: ALL_TRACKS.map((track) => ({
				title: `Track ${String(track.trackNumber).padStart(2, '0')}: ${track.title}`,
				url: `/module/${track.slug}`,
				description: track.summary
			}))
		},
		{
			title: 'Interactive Tools & Telemetry',
			links: [
				{
					title: 'Benchmarks & Telemetry Dashboard',
					url: '/benchmarks',
					description:
						'Empirical latency, token throughput, and satisfaction rubrics comparing gemma-4-e4b-it, gemma-4-e2b-it, gemma-3-1b-it, and functiongemma-270m-it.'
				},
				{
					title: 'Interactive SSE Chat Playground',
					url: '/chat',
					description:
						'Live browser-side simulation of token streaming, latency jitter (TTFT & ITL), and Pydantic schema validation.'
				}
			]
		}
	],
	notes: [
		'Prototype First: Build fast, testable, and lean prototypes of AI backends and web interfaces. Avoid premature optimization or heavy enterprise infrastructure.',
		'Deterministic & Fast Testing: Keep unit tests fast and deterministic with pytest-mock and in-memory MagicMock. Use pytest-asyncio (asyncio_mode = "auto") for native async def route and ASGI controller tests with zero network flakiness.',
		'Target Models (<=4B Parameters): Systematically benchmark prototypes across open-weight instruction-tuned LLMs with <=4B total/effective parameters (gemma-4-e4b-it, gemma-4-e2b-it, gemma-3-1b-it, functiongemma-270m-it).',
		'Live Concurrent Benchmarks: Separate unit tests from live model evaluations (/benchmarks). Use AsyncOpenAI, asyncio.gather(), and asyncio.Semaphore(10) invoked via Python built-in asyncio.run().',
		'Fail-Fast Configuration: Centralize all environment configuration in app/config.py using pydantic-settings (BaseSettings) and module-level singleton settings = Settings(). Mask all API keys with SecretStr.',
		'Streaming Protocols: Produce Server-Sent Events (SSE) via Quart native async generator (Response(generate())) or Litestar ServerSentEvent. Consume on clients via either Python HTTPX2 async clients or htmx-ext-sse (hypermedia).'
	]
});
