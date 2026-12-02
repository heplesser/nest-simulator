# -*- coding: utf-8 -*-
#
# test_connect_after_simulate_in_transit.py
#
# This file is part of NEST.
#
# Copyright (C) 2004 The NEST Initiative
#
# NEST is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 2 of the License, or
# (at your option) any later version.
#
# NEST is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with NEST.  If not, see <http://www.gnu.org/licenses/>.

"""
Spikes in transit across a change of connectivity between two ``Simulate()`` calls.

The spikes of the last time slice of a ``Simulate()`` call are delivered at the beginning of the next call. A
``Connect()`` or ``Disconnect()`` in between must not change where these spikes go (#3489). The tests compare
compressed and uncompressed spike delivery; each MPI process compares the spikes it records.
"""

import nest
import numpy as np
import pytest

pytestmark = pytest.mark.skipif_missing_threads


def recorded(sr):
    ev = sr.events
    order = np.lexsort((ev["senders"], ev["times"]))
    return np.array([ev["times"][order], ev["senders"][order]]).T


def parrot_case(compressed):
    """
    p_a spikes at 9.5 ms, in the last slice of the first Simulate(), and is connected to p_t only. The new
    connection p_new -> p_x has a smaller source node ID than p_a and shifts the compressed indices.
    """

    nest.ResetKernel()
    nest.use_compressed_spikes = compressed
    p_new, p_a, p_t, p_x = nest.Create("parrot_neuron", 4)
    sg = nest.Create("spike_generator", params={"spike_times": [8.5]})
    sr = nest.Create("spike_recorder")
    nest.Connect(sg, p_a, syn_spec={"delay": 1.0})
    nest.Connect(p_a, p_t, syn_spec={"delay": 1.0})
    nest.Connect(p_a + p_t + p_x, sr)
    nest.Simulate(10.0)
    nest.Connect(p_new, p_x, syn_spec={"delay": 1.0})
    nest.Simulate(5.0)
    return recorded(sr), (p_a.global_id, p_t.global_id)


def network_case(compressed, disconnect, rs, run):
    lbl = f"c{compressed}/s{rs}_r{run:02d}"
    nest.ResetKernel()
    nest.set(local_num_threads=2, rng_seed=rs, use_compressed_spikes=compressed, overwrite_files=True, verbosity=nest.VerbosityLevel.ERROR)
    nest.CopyModel("static_synapse", "syn_new", {"weight": -20.0, "delay": 0.1})
    n_ex, n_in = 80, 20
    neurons = nest.Create("iaf_psc_exp", n_ex + n_in, params={"I_e": 300.0})
    neurons.V_m = nest.random.uniform(-70.0, -55.0)
    noise = nest.Create("poisson_generator", params={"rate": 8000.0})
    sr = nest.Create("spike_recorder")
    sr2 = nest.Create("spike_recorder", params={"label": f"{lbl}_A", "record_to": "ascii"})
    nest.Connect(noise, neurons, syn_spec={"weight": 15.0, "delay": 0.1})
    nest.Connect(neurons[:n_ex], neurons, {"rule": "fixed_indegree", "indegree": 20}, {"weight": 10.0, "delay": 0.1})
    nest.Connect(neurons[n_ex:], neurons, {"rule": "fixed_indegree", "indegree": 10}, {"weight": -40.0, "delay": 0.1})
    nest.Connect(neurons, sr+sr2, syn_spec={"delay": 0.1})
    nest.Simulate(100.0)
    nest.Connect(neurons[n_ex:], neurons[:n_ex], {"rule": "pairwise_bernoulli", "p": 0.2}, {"synapse_model": "syn_new"})
    if disconnect:
        nest.GetConnections(synapse_model="syn_new")[::2].disconnect()
    sr2.label = f"{lbl}_B"
    nest.Simulate(100.0)
    print(nest.min_delay, nest.max_delay)
    return recorded(sr)

"""
def test_parrot_spike_in_transit_reaches_original_target():
    spikes = {c: parrot_case(c) for c in (False, True)}
    assert spikes[True] == spikes[False]
    events, (p_a, p_t) = spikes[True]
    if nest.NumProcesses() == 1:
        assert events == np.array([(9.5, p_a), (10.5, p_t)])
"""

@pytest.mark.parametrize("run", range(10))
@pytest.mark.parametrize("rs", [20]) #range(11, 31, 3))
@pytest.mark.parametrize("disconnect", [True])
def test_network_compressed_equals_uncompressed(disconnect, rs, run):
    np.testing.assert_array_equal(network_case(True, disconnect, rs, run), network_case(False, disconnect, rs, run))
