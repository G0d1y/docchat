import type { NextConfig } from 'next'

// The panel becomes plain files that the Python server hands out, so there is one program to run and one address.
const config: NextConfig = { output: 'export' }
export default config
